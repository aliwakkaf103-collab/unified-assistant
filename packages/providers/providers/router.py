from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any

from providers.failure import REASON_AR, REASON_EN, FailureMemory
from providers.llm import GeminiLLMProvider, LLMMessage, LLMProvider, LLMResponse, MockLLMProvider, OpenAILLMProvider, ToolSpec


@dataclass(frozen=True)
class ModelProfile:
    provider: str
    model_id: str
    quality_tier: int  # 1=fast/economy, 2=balanced, 3=frontier
    cost_per_1k_in_usd: float
    cost_per_1k_out_usd: float
    avg_latency_ms: int
    supports_tools: bool = True
    supports_json: bool = True


DEFAULT_MODEL_CATALOG: list[ModelProfile] = [
    ModelProfile("gemini", "gemini-3.5-flash-lite", quality_tier=2, cost_per_1k_in_usd=0.00015, cost_per_1k_out_usd=0.0006, avg_latency_ms=600),
    ModelProfile("openai", "gpt-4o-mini", quality_tier=2, cost_per_1k_in_usd=0.00015, cost_per_1k_out_usd=0.0006, avg_latency_ms=500),
    ModelProfile("gemini", "gemini-flash-lite-latest", quality_tier=1, cost_per_1k_in_usd=0.0001, cost_per_1k_out_usd=0.0004, avg_latency_ms=350),
    ModelProfile("openai", "gpt-4o", quality_tier=3, cost_per_1k_in_usd=0.0025, cost_per_1k_out_usd=0.01, avg_latency_ms=1200),
]


def load_pricing_catalog() -> list[ModelProfile]:
    raw = os.getenv("MODEL_PRICING_JSON")
    if not raw:
        return DEFAULT_MODEL_CATALOG
    try:
        items = json.loads(raw)
        catalog = [ModelProfile(**item) for item in items]
    except (ValueError, TypeError):
        # Malformed MODEL_PRICING_JSON must not stop every task from running; use the built-in catalog.
        logging.getLogger("a30.providers.router").error("MODEL_PRICING_JSON is invalid; using default model catalog")
        return DEFAULT_MODEL_CATALOG
    return catalog or DEFAULT_MODEL_CATALOG


def calculate_cost_usd(profile: ModelProfile, tokens_in: int, tokens_out: int) -> float:
    return round(
        (tokens_in / 1000.0) * profile.cost_per_1k_in_usd + (tokens_out / 1000.0) * profile.cost_per_1k_out_usd,
        6,
    )


class ModelRouter:
    """Selects optimal LLM model by task type, complexity, budget, and availability with bounded fallback."""

    def __init__(
        self,
        *,
        providers: dict[str, LLMProvider] | None = None,
        catalog: list[ModelProfile] | None = None,
        preferred_by_task: dict[str, str] | None = None,
    ) -> None:
        self.catalog = catalog or load_pricing_catalog()
        self.providers = providers if providers is not None else self._discover_configured_providers()
        self.preferred_by_task = preferred_by_task or {}
        # Latest failure class per provider:model (Korona-derived policy):
        # hard-dead classes skip the model for the probe window; quota/timeouts never skip.
        self.failures = FailureMemory()

    def failure_report(self, *, ar: bool = True) -> dict[str, str]:
        """Honest per-model reason strings for the latest recorded failures."""
        return self.failures.report(ar=ar)

    def status(self) -> list[dict[str, Any]]:
        """Known model status WITHOUT any network call: configuration, cooldown
        state, and the latest recorded failure reason per catalog model. This is
        the default /model view; a live probe must be explicitly authorized."""
        out: list[dict[str, Any]] = []
        for m in self.catalog:
            key = f"{m.provider}:{m.model_id}"
            configured = m.provider in self.providers
            rec = self.failures.records.get(key)
            out.append({
                "provider": m.provider,
                "model_id": m.model_id,
                "configured": configured,
                "cooldown_skip": self.failures.skipped(key),
                "last_failure_ar": REASON_AR[rec.cls] if rec else "",
                "last_failure_en": REASON_EN[rec.cls] if rec else "",
            })
        return out

    def probe(self, *, timeout_seconds: float = 10.0) -> list[dict[str, Any]]:
        """Live /model probe: which configured catalog models answer right now.

        One tiny call per configured catalog model; failures are classified and
        recorded (so a hard-dead model is then skipped in normal traffic) and
        reported with honest bilingual reasons. Never claims a model works
        without a live answer.
        """
        out: list[dict[str, Any]] = []
        for m in self.catalog:
            provider = self.providers.get(m.provider)
            if provider is None:
                continue
            try:
                provider.generate(messages=[LLMMessage(role="user", content="ping")], model=m.model_id, timeout_seconds=timeout_seconds)
                out.append({"provider": m.provider, "model_id": m.model_id, "ok": True, "reason_ar": "", "reason_en": ""})
            except Exception as exc:
                cls = self.failures.record(f"{m.provider}:{m.model_id}", exc)
                out.append({"provider": m.provider, "model_id": m.model_id, "ok": False, "reason_ar": REASON_AR[cls], "reason_en": REASON_EN[cls]})
        return out

    @staticmethod
    def _discover_configured_providers() -> dict[str, LLMProvider]:
        app_env = os.getenv("APP_ENV", "development").lower()
        requested = os.getenv("MODEL_PROVIDER", "auto").strip().lower()
        if requested not in {"auto", "openai", "gemini", "mock"}:
            raise RuntimeError("MODEL_PROVIDER must be 'auto', 'openai', or 'gemini'.")
        if requested == "mock":
            if app_env in {"production", "staging"}:
                raise RuntimeError("Mock model provider is forbidden in staging/production.")
            return {"mock": MockLLMProvider()}

        keys = {
            "openai": os.getenv("OPENAI_API_KEY", "").strip(),
            "gemini": os.getenv("GEMINI_API_KEY", "").strip(),
        }
        selected = ("openai", "gemini") if requested == "auto" else (requested,)
        out: dict[str, LLMProvider] = {}
        for name in selected:
            key = keys.get(name, "")
            if not key:
                if requested != "auto":
                    raise RuntimeError(f"MODEL_PROVIDER='{requested}' requires its matching API key.")
                continue
            out[name] = OpenAILLMProvider(key) if name == "openai" else GeminiLLMProvider(key)

        if not out:
            if app_env in {"production", "staging"}:
                raise RuntimeError("At least one real LLM provider key (OPENAI_API_KEY or GEMINI_API_KEY) is required in staging/production.")
            out["mock"] = MockLLMProvider()
        return out

    def select_candidates(
        self,
        *,
        task_type: str,
        complexity: str = "medium",  # low | medium | high
        remaining_budget_usd: float = 5.0,
        require_tools: bool = False,
        require_json: bool = False,
        pinned_model: str | None = None,
    ) -> tuple[list[ModelProfile], str]:
        if "mock" in self.providers and len(self.providers) == 1:
            return [ModelProfile("mock", "mock-v1", quality_tier=1, cost_per_1k_in_usd=0.0001, cost_per_1k_out_usd=0.0002, avg_latency_ms=5)], "dev_mock_only"

        min_tier = {"low": 1, "medium": 2, "high": 3}.get(complexity, 2)
        preferred_model = self.preferred_by_task.get(task_type)

        eligible = [
            m
            for m in self.catalog
            if m.provider in self.providers
            and (not require_tools or m.supports_tools)
            and (not require_json or m.supports_json)
            and (m.cost_per_1k_in_usd * 2 + m.cost_per_1k_out_usd * 1) <= remaining_budget_usd
        ]
        # Skip models whose latest failure was hard-dead inside the probe window,
        # but never empty the pool: if every candidate is dead, keep them so the
        # caller still gets a bounded retry and an honest all-failed error.
        alive = [m for m in eligible if not self.failures.skipped(f"{m.provider}:{m.model_id}")]
        if alive:
            eligible = alive
        if not eligible:
            raise RuntimeError("No eligible model fits remaining budget and configured providers.")

        def rank_key(m: ModelProfile) -> tuple[int, int, float, int]:
            is_preferred = 0 if preferred_model and m.model_id == preferred_model else 1
            tier_gap = 0 if m.quality_tier >= min_tier else 1
            est_cost = m.cost_per_1k_in_usd + m.cost_per_1k_out_usd
            return (is_preferred, tier_gap, est_cost, m.avg_latency_ms)

        ranked = sorted(eligible, key=rank_key)
        if pinned_model:
            # A user's pinned model (Korona /model semantics) goes first when its
            # provider is configured; failure falls back and is recorded normally.
            for i, m in enumerate(ranked):
                if m.model_id == pinned_model:
                    ranked.insert(0, ranked.pop(i))
                    break
        reason = f"task={task_type},complexity={complexity},budget={remaining_budget_usd:.4f},selected={ranked[0].provider}:{ranked[0].model_id}"
        return ranked, reason

    def generate_with_fallback(
        self,
        *,
        messages: list[LLMMessage],
        task_type: str,
        complexity: str = "medium",
        remaining_budget_usd: float = 5.0,
        tools: list[ToolSpec] | None = None,
        json_mode: bool = False,
        timeout_seconds: float = 30.0,
        pinned_model: str | None = None,
    ) -> tuple[LLMResponse, ModelProfile, str]:
        candidates, reason = self.select_candidates(
            task_type=task_type,
            complexity=complexity,
            remaining_budget_usd=remaining_budget_usd,
            require_tools=bool(tools),
            require_json=json_mode,
            pinned_model=pinned_model,
        )

        errors: list[str] = []
        for profile in candidates[:3]:  # Bounded fallback (max 3 candidates, no infinite loops)
            provider = self.providers[profile.provider]
            try:
                resp = provider.generate(
                    messages=messages,
                    model=profile.model_id,
                    tools=tools,
                    json_mode=json_mode,
                    timeout_seconds=timeout_seconds,
                )
                return resp, profile, reason
            except Exception as exc:
                cls = self.failures.record(f"{profile.provider}:{profile.model_id}", exc)
                errors.append(f"{profile.provider}:{profile.model_id}={type(exc).__name__}({cls})")
                continue
        raise RuntimeError(f"All model candidates failed: {', '.join(errors)}")
