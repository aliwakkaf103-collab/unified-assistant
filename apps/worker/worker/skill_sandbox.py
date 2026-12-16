from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from domain import AutonomyLevel
from providers.tool_gateway import ProductionToolGateway

REQUIRED_MANIFEST_KEYS = {
    "skill_id",
    "name",
    "version",
    "description",
    "inputs",
    "outputs",
    "permissions",
    "allowed_tools",
    "model_policy",
    "budget_limits",
    "timeout",
    "execution_policy",
}

FORBIDDEN_PERMISSIONS = {
    "root",
    "host_fs",
    "docker_socket",
    "raw_db",
    "raw_redis",
    "raw_secrets",
    "shell_exec",
    "network_unrestricted",
}

HOST_FORBIDDEN_PATHS = ("/etc/", "/var/run/docker.sock", "/proc/", "/sys/", "/root/")


class SkillManifestError(ValueError):
    pass


class SkillSandboxViolation(PermissionError):
    pass


class SkillSandboxUnavailableError(RuntimeError):
    """Raised in staging/production when no verified OS/MicroVM isolation runtime (gVisor/Firecracker) is available."""


ADAPTER_ENV = "SKILL_EXEC_ADAPTER"
ADAPTER_ACK_ENV = "SKILL_EXEC_ACK_WEAKER_ISOLATION"
ADAPTER_GATEWAY_MEDIATED = "gateway_mediated"
GATEWAY_MEDIATED_RUNTIME = "gateway-mediated-free"
MAX_STEPS_HARD_CAP = 10
MAX_PAYLOAD_BYTES = 16 * 1024
MAX_INPUT_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 256 * 1024


def selected_free_adapter() -> str | None:
    """Return the opt-in free adapter name, or None when not enabled.

    Fail closed: an unknown value raises instead of silently enabling anything,
    and in production/staging the operator must also acknowledge in
    SKILL_EXEC_ACK_WEAKER_ISOLATION=1 that this is weaker than gVisor/Firecracker.
    """
    raw = os.getenv(ADAPTER_ENV, "").strip().lower()
    if not raw or raw in {"none", "off", "disabled"}:
        return None
    if raw != ADAPTER_GATEWAY_MEDIATED:
        raise SkillSandboxUnavailableError(f"Unknown {ADAPTER_ENV} value; skill execution stays disabled.")
    if os.getenv("APP_ENV", "development").lower() in {"production", "staging"} and os.getenv(ADAPTER_ACK_ENV, "") != "1":
        raise SkillSandboxUnavailableError(
            f"{ADAPTER_ENV}={ADAPTER_GATEWAY_MEDIATED} requires {ADAPTER_ACK_ENV}=1 in staging/production; skill execution stays disabled."
        )
    return raw


def detect_isolation_backend() -> str:
    """Detect an operational isolation runtime; environment hints are never trusted."""
    runsc = shutil.which("runsc")
    docker = shutil.which("docker")
    if runsc and docker:
        try:
            result = subprocess.run(
                [docker, "info", "--format", "{{json .Runtimes}}"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if result.returncode == 0:
                runtimes = json.loads(result.stdout or "{}")
                if isinstance(runtimes, dict) and "runsc" in runtimes:
                    return "gvisor"
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
            pass

    firecracker = shutil.which("firecracker")
    kvm_device = Path("/dev/kvm")
    if firecracker and kvm_device.exists() and os.access(kvm_device, os.R_OK | os.W_OK):
        return "firecracker"
    return "none"


def build_gvisor_command(
    *,
    image: str,
    workdir: str,
    memory_mb: int = 128,
    cpus: float = 0.5,
    pids_limit: int = 32,
) -> list[str]:
    """Build hardened rootless gVisor (runsc) ephemeral container command."""
    return [
        "docker",
        "run",
        "--rm",
        "--runtime=runsc",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        f"--memory={memory_mb}m",
        f"--cpus={cpus}",
        f"--pids-limit={pids_limit}",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=16m",
        f"--volume={workdir}:/workspace:ro",
        image,
    ]


def validate_skill_manifest(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(manifest, dict):
        return ["Manifest must be a JSON object"]

    missing = sorted(REQUIRED_MANIFEST_KEYS - set(manifest.keys()))
    if missing:
        errors.append(f"Missing required manifest keys: {', '.join(missing)}")

    perms = manifest.get("permissions", [])
    if not isinstance(perms, list):
        errors.append("permissions must be a list")
    else:
        bad_perms = [p for p in perms if str(p).lower() in FORBIDDEN_PERMISSIONS]
        if bad_perms:
            errors.append(f"Forbidden permissions requested: {', '.join(bad_perms)}")

    gw = ProductionToolGateway()
    registered_tools = {t["name"] for t in gw.list_tools()}
    allowed_tools = manifest.get("allowed_tools", [])
    if not isinstance(allowed_tools, list):
        errors.append("allowed_tools must be a list")
    else:
        unregistered = [t for t in allowed_tools if t not in registered_tools]
        if unregistered:
            errors.append(f"Unregistered or forbidden tools in allowed_tools: {', '.join(unregistered)}")

    timeout = manifest.get("timeout", 0)
    if not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 120:
        errors.append("timeout must be between 1 and 120 seconds")

    exec_policy = manifest.get("execution_policy", {})
    if not isinstance(exec_policy, dict):
        errors.append("execution_policy must be an object")
    else:
        if exec_policy.get("allow_host_fs") is True:
            errors.append("execution_policy.allow_host_fs cannot be true")
        if exec_policy.get("allow_docker_socket") is True:
            errors.append("execution_policy.allow_docker_socket cannot be true")
        allowlist = exec_policy.get("egress_allowlist", [])
        if not isinstance(allowlist, list) or not all(isinstance(h, str) for h in allowlist):
            errors.append("execution_policy.egress_allowlist must be a list of hostnames")
        if not isinstance(exec_policy.get("steps", []), list):
            errors.append("execution_policy.steps must be a list")

    budget = manifest.get("budget_limits", {})
    if not isinstance(budget, dict):
        errors.append("budget_limits must be an object")
    else:
        cost = budget.get("max_cost_usd", 0.5)
        if isinstance(cost, bool) or not isinstance(cost, (int, float)) or cost < 0:
            errors.append("budget_limits.max_cost_usd must be a non-negative number")

    return errors


@dataclass(frozen=True)
class SandboxExecutionResult:
    ok: bool
    output: dict[str, Any]
    duration_ms: int
    sandbox_runtime: str
    error: str | None = None


def _free_adapter_ready() -> bool:
    try:
        return selected_free_adapter() is not None
    except SkillSandboxUnavailableError:
        return False


class SkillSandboxRunner:
    """
    Hardened Skill Sandbox Runner (P7.1):
    - Production/Staging FAIL-CLOSED: refuses untrusted skill execution if gVisor (runsc) or Firecracker is unavailable.
    - All tool invocations are strictly mediated through ProductionToolGateway.
    """

    def __init__(self, tool_gateway: ProductionToolGateway | None = None) -> None:
        self.tool_gateway = tool_gateway or ProductionToolGateway()

    def run_static_security_checks(self, manifest: dict[str, Any]) -> dict[str, Any]:
        errors = validate_skill_manifest(manifest)
        backend = detect_isolation_backend()
        return {
            "passed": len(errors) == 0,
            "errors": errors,
            "isolation_backend": backend,
            "runtime_available": backend in {"gvisor", "firecracker"},
            "execution_adapter_ready": _free_adapter_ready(),
            "free_adapter": "gateway_mediated" if _free_adapter_ready() else None,
            "production_ready": False,
            "isolation_profile": {
                "rootless": True,
                "network_default_deny": True,
                "host_fs_mounted": False,
                "docker_socket_mounted": False,
                "max_memory_mb": int(manifest.get("execution_policy", {}).get("max_memory_mb", 128)),
                "max_cpu": float(manifest.get("execution_policy", {}).get("max_cpu", 0.5)),
                "pids_limit": 32,
            },
        }

    def execute_skill(
        self,
        *,
        tenant_id: str,
        manifest: dict[str, Any],
        inputs: dict[str, Any],
        approval_valid: bool = False,
    ) -> SandboxExecutionResult:
        policy = manifest.get("execution_policy") if isinstance(manifest, dict) else None
        if isinstance(policy, dict) and policy.get("reference_only") is True:
            raise SkillSandboxViolation("Imported guidance references are not executable")
        t0 = time.monotonic()
        app_env = os.getenv("APP_ENV", "development").lower()
        backend = detect_isolation_backend()

        free_adapter = selected_free_adapter()
        if free_adapter is None and app_env in {"production", "staging"}:
            if backend != "gvisor":
                raise SkillSandboxUnavailableError(
                    f"Untrusted skill execution is blocked because the detected '{backend}' backend has no verified execution adapter."
                )
            raise SkillSandboxUnavailableError(
                "Untrusted skill execution remains disabled: the current runner performs tool calls in the host process after a gVisor preflight. A real isolated execution adapter must be implemented before production enablement."
            )

        errors = validate_skill_manifest(manifest)
        if errors:
            return SandboxExecutionResult(
                ok=False,
                output={},
                duration_ms=int((time.monotonic() - t0) * 1000),
                sandbox_runtime=backend,
                error="; ".join(errors),
            )

        serialized_in = json.dumps(inputs, ensure_ascii=False)
        if free_adapter and len(serialized_in.encode("utf-8")) > MAX_INPUT_BYTES:
            raise SkillSandboxViolation("Skill inputs exceed the size limit")
        for bad_path in HOST_FORBIDDEN_PATHS:
            if bad_path in serialized_in:
                raise SkillSandboxViolation(f"Host filesystem path '{bad_path}' is forbidden in sandbox")

        exec_policy = manifest.get("execution_policy", {})
        egress_allowlist = set(exec_policy.get("egress_allowlist", []))
        requested_url = str(inputs.get("target_url", ""))
        if requested_url:
            host = urlparse(requested_url).hostname or ""
            if host not in egress_allowlist:
                raise SkillSandboxViolation(f"Network egress to '{host}' denied (not in egress_allowlist)")

        allowed_tools = set(manifest.get("allowed_tools", []))
        budget_max = float(manifest.get("budget_limits", {}).get("max_cost_usd", 0.5))

        timeout_s = float(manifest.get("timeout", 30))
        deadline = t0 + timeout_s
        runtime_label = GATEWAY_MEDIATED_RUNTIME if free_adapter else f"{backend}-mediated"
        steps_cfg = exec_policy.get("steps", [])
        if free_adapter:
            if not isinstance(steps_cfg, list) or len(steps_cfg) > MAX_STEPS_HARD_CAP:
                raise SkillSandboxViolation(f"Skill declares more than {MAX_STEPS_HARD_CAP} steps")
            for step in steps_cfg:
                if not isinstance(step, dict):
                    raise SkillSandboxViolation("Each step must be an object")
                step_blob = json.dumps(step, ensure_ascii=False, default=str)
                if len(step_blob.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                    raise SkillSandboxViolation("Step payload exceeds the size limit")
                for bad_path in HOST_FORBIDDEN_PATHS:
                    if bad_path in step_blob:
                        raise SkillSandboxViolation(f"Host filesystem path '{bad_path}' is forbidden in sandbox")
                step_url = str((step.get("payload") or {}).get("target_url", "")) if isinstance(step.get("payload"), dict) else ""
                if step_url and (urlparse(step_url).hostname or "") not in egress_allowlist:
                    raise SkillSandboxViolation("Network egress denied (not in egress_allowlist)")

        if free_adapter:
            # Deadlines are not propagated into gateway calls and a timed-out thread keeps running,
            # so a side-effect tool could still complete after the caller saw a timeout. Until that
            # is fixed the free adapter only runs tools the gateway marks side_effect=False.
            known = {str(t.get("name")): t.get("side_effect") for t in self.tool_gateway.list_tools()}
            wanted = {str(st.get("tool", "")) for st in steps_cfg} or set(allowed_tools)
            blocked = sorted(n for n in wanted if known.get(n) is not False)
            if blocked:
                raise SkillSandboxViolation(
                    "Free gateway_mediated adapter allows only read-only tools; not allowed: " + ", ".join(blocked)
                )

        def _run() -> tuple[bool, list[dict[str, Any]], str | None]:
            with tempfile.TemporaryDirectory(prefix=f"a30_sbx_{tenant_id[:8]}_") as tmp_dir:
                steps = list(steps_cfg)
                if not steps:
                    steps = [{"tool": next(iter(allowed_tools), "knowledge_search"), "payload": {"query": str(inputs.get("query", manifest["name"]))}}]
                outs: list[dict[str, Any]] = []
                for step in steps:
                    if time.monotonic() > deadline:
                        return False, outs, "Skill execution timed out"
                    tool_name = str(step.get("tool", ""))
                    payload = dict(step.get("payload", {}))
                    if not payload and "query" in inputs:
                        payload = {"query": str(inputs["query"])}
                    outcome = self.tool_gateway.execute(
                        tool_name,
                        payload,
                        tenant_id=tenant_id,
                        allowed_tools=allowed_tools,
                        autonomy_level=AutonomyLevel.L3_LIMITED,
                        remaining_budget_usd=budget_max,
                        approval_valid=approval_valid,
                    )
                    if not outcome.ok:
                        return False, outs, outcome.error
                    outs.append({"tool": tool_name, "output": outcome.output})
                    if free_adapter and len(json.dumps(outs, default=str).encode("utf-8")) > MAX_OUTPUT_BYTES:
                        return False, outs[:-1], "Skill output exceeded the size limit"
                (Path(tmp_dir) / "run.json").write_text(json.dumps({"steps": len(outs)}), encoding="utf-8")
                return True, outs, None

        if free_adapter:
            box: dict[str, Any] = {}

            def _target() -> None:
                try:
                    box["r"] = _run()
                except BaseException as exc:  # noqa: BLE001 - never leak internals
                    box["e"] = type(exc).__name__

            th = threading.Thread(target=_target, name="a30-skill-exec", daemon=True)
            th.start()
            th.join(timeout=max(0.05, deadline - time.monotonic()))
            if th.is_alive():
                ok, step_outputs, err = False, [], "Skill execution timed out"
            elif "e" in box:
                ok, step_outputs, err = False, [], "Skill execution failed"
            else:
                ok, step_outputs, err = box["r"]
        else:
            ok, step_outputs, err = _run()
        if not ok:
            return SandboxExecutionResult(
                ok=False,
                output={"completed_steps": step_outputs},
                duration_ms=int((time.monotonic() - t0) * 1000),
                sandbox_runtime=runtime_label,
                error=err,
            )

        return SandboxExecutionResult(
            ok=True,
            output={"results": step_outputs, "sandbox_cleaned": True, "isolation_backend": backend, "execution_adapter": free_adapter},
            duration_ms=int((time.monotonic() - t0) * 1000),
            sandbox_runtime=runtime_label,
        )
