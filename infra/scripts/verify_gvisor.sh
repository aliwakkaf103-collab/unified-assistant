#!/usr/bin/env bash
set -euo pipefail

echo "[1/3] Checking gVisor (runsc) or Firecracker availability..."
if command -v runsc >/dev/null 2>&1; then
  echo "OK: runsc binary found at $(command -v runsc)"
  runsc --version
elif command -v firecracker >/dev/null 2>&1; then
  echo "OK: firecracker binary found at $(command -v firecracker)"
  firecracker --version
else
  echo "FAIL: Neither runsc (gVisor) nor firecracker is installed on this host."
  exit 1
fi

echo "[2/3] Checking Docker runtime registration..."
if command -v docker >/dev/null 2>&1; then
  docker info --format '{{json .Runtimes}}' | grep -q "runsc" && echo "OK: Docker runsc runtime registered." || {
    echo "FAIL: Docker does not have runsc runtime configured in /etc/docker/daemon.json"
    exit 1
  }
fi

echo "[3/3] Running isolated smoke test..."
docker run --rm --runtime=runsc --network=none --read-only --cap-drop=ALL --user=65534:65534 alpine:3.20 uname -a
echo "PASS: gVisor isolation verified."
