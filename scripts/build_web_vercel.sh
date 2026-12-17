#!/usr/bin/env bash
set -euo pipefail
cd apps/web
npm ci --no-audit --no-fund
VITE_REX_PRIVATE_PILOT=1 npm run build
