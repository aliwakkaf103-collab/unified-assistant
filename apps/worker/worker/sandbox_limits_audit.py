"""F02 Skill sandbox limits audit: verify the hardened container command and manifest limits."""

from __future__ import annotations

from typing import Any

REQUIRED_FLAGS = (
    "--rm", "--runtime=runsc", "--network=none", "--read-only", "--cap-drop=ALL",
    "--security-opt=no-new-privileges", "--user=65534:65534",
)
FORBIDDEN_FRAGMENTS = ("--privileged", "docker.sock", "--network=host", "--pid=host", "--cap-add", "--volume=/:")
MAX_MEMORY_MB = 512
MAX_CPUS = 2.0
MAX_PIDS = 128


def audit_command(cmd: list[str]) -> list[str]:
    findings: list[str] = []
    for flag in REQUIRED_FLAGS:
        if flag not in cmd:
            findings.append(f"missing required flag {flag}")
    joined = " ".join(cmd)
    for frag in FORBIDDEN_FRAGMENTS:
        if frag in joined:
            findings.append(f"forbidden option present: {frag}")
    for arg in cmd:
        if arg.startswith("--memory=") and int(arg.split("=")[1].rstrip("m")) > MAX_MEMORY_MB:
            findings.append("memory limit above audit ceiling")
        if arg.startswith("--cpus=") and float(arg.split("=")[1]) > MAX_CPUS:
            findings.append("cpu limit above audit ceiling")
        if arg.startswith("--pids-limit=") and int(arg.split("=")[1]) > MAX_PIDS:
            findings.append("pids limit above audit ceiling")
        if arg.startswith("--volume=") and not arg.endswith(":ro"):
            findings.append(f"writable volume mount: {arg}")
    for needed in ("--memory=", "--cpus=", "--pids-limit="):
        if not any(a.startswith(needed) for a in cmd):
            findings.append(f"missing resource limit {needed}")
    return findings


def audit_manifest_limits(manifest: dict[str, Any]) -> list[str]:
    policy = manifest.get("execution_policy") or {}
    out: list[str] = []
    if float(policy.get("max_memory_mb", 128)) > MAX_MEMORY_MB:
        out.append("execution_policy.max_memory_mb above ceiling")
    if float(policy.get("max_cpu", 0.5)) > MAX_CPUS:
        out.append("execution_policy.max_cpu above ceiling")
    if not 0 < float(manifest.get("timeout", 0) or 0) <= 120:
        out.append("timeout must be within 1..120 seconds")
    return out
