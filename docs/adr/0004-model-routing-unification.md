# ADR 0004: Model routing unification (A30 router + Korona LiteLLM chain)

Status: proposed (design record; implementation pending).

## Context

The unified repository carries two model-routing stacks:

- **A30** `packages/providers/providers/router.py`: a catalog of `ModelProfile`
  entries (quality tier, cost, latency, tools/JSON support), task-type
  preferences, budget-aware candidate ranking, bounded fallback over the top 3
  candidates, and provider adapters in `llm.py` (OpenAI, Gemini, mock).
  Tenant-scoped cost accounting and usage flushing exist around it.
- **Korona** `app/brain/router.py` (v4.84, not yet ported): a LiteLLM-based
  fallback chain per task kind (fast/deep/code/vision):
  Gemini -> Groq -> OpenRouter `:free` -> Ollama. Per-model cooldown on
  failure, error classification (quota/retired/auth/timeout/bad_endpoint),
  honest Arabic reason strings for `/model`, startup probes that skip
  permanently-dead models for 30 minutes, and env-overridable model names
  (free-tier models change weekly).

Both exist because free tiers are volatile: models retire or hit quota
without notice, and the assistant must keep answering honestly.

## Decision (direction)

One routing interface, A30's shape: catalog + task-type selection + bounded
fallback + cost accounting, because it is tenant-scoped and budget-aware,
which a multi-user public product needs. Korona contributes what A30 lacks:

1. **Failure classification and cooldowns**: Korona's `classify_error`
   taxonomy (quota / retired / auth / timeout / bad_endpoint / empty) with
   per-model cooldowns, and the rule that quota is temporary but
   retired/auth/bad_endpoint/empty skip the model for a probe window.
2. **Live probing**: a `/model`-style probe that lists only models that
   actually answer, with the reason for each that does not. Never hardcode
   that a model works.
3. **Env-overridable model names** per provider/kind, since free-tier model
   IDs change weekly.
4. **Honest user-facing reasons** (Arabic) for why a model did not answer.

Provider adapters keep A30's typed `LLMMessage`/`LLMResponse` contract;
a LiteLLM adapter becomes one provider implementation behind that contract
rather than a second router.

## Consequences

- The chat reply path keeps calling `tracked_generate` / `ModelRouter`;
  the port lands inside `packages/providers` and is invisible to channels.
- Model identity stays env-configurable; no model ID is hardcoded as working.
- Cost/budget accounting applies uniformly once Korona-style providers join
  the catalog.
- Not in this ADR: per-user model pins (Korona `pinstore`), which arrive with
  the preferences port.

## Evidence status

Design only. The current chat reply path works with configured providers or
the dev mock; no unified router code exists yet. Synthetic tests and the
clean-install probe are the only evidence so far; nothing live was exercised.
