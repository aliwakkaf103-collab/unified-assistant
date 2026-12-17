#!/usr/bin/env bash
set -euo pipefail
cd apps/web
npm ci --no-audit --no-fund
npm run build
