#!/bin/sh
set -eu

fail() {
  echo "[preflight] ERROR: $1" >&2
  exit 1
}

require_secret() {
  name="$1"
  value="$2"
  minimum="$3"
  [ -n "$value" ] || fail "$name is required"
  [ "${#value}" -ge "$minimum" ] || fail "$name must contain at least $minimum characters"
  case "$value" in
    REPLACE_*|replace_*|change_me*|changeme*|YOUR_*|your_*|secret)
      fail "$name still contains a placeholder/default value"
      ;;
  esac
}

require_secret POSTGRES_ADMIN_PASSWORD "${POSTGRES_ADMIN_PASSWORD:-}" 24
require_secret POSTGRES_APP_PASSWORD "${POSTGRES_APP_PASSWORD:-}" 24
require_secret REDIS_PASSWORD "${REDIS_PASSWORD:-}" 24
require_secret APP_SECRET_KEY "${APP_SECRET_KEY:-}" 32
require_secret OAUTH_TOKEN_ENCRYPTION_KEY "${OAUTH_TOKEN_ENCRYPTION_KEY:-}" 32
require_secret GRAFANA_ADMIN_PASSWORD "${GRAFANA_ADMIN_PASSWORD:-}" 24

if [ -n "${OPENAI_API_KEY:-}" ]; then
  require_secret OPENAI_API_KEY "$OPENAI_API_KEY" 20
fi
if [ -n "${GEMINI_API_KEY:-}" ]; then
  require_secret GEMINI_API_KEY "$GEMINI_API_KEY" 20
fi
if [ -z "${OPENAI_API_KEY:-}" ] && [ -z "${GEMINI_API_KEY:-}" ]; then
  fail "At least one real LLM provider key (OPENAI_API_KEY or GEMINI_API_KEY) is required"
fi

origins="${CORS_ALLOWED_ORIGINS:-}"
[ -n "$origins" ] || fail "CORS_ALLOWED_ORIGINS is required"
case "$origins" in
  https://*) ;;
  *) fail "CORS_ALLOWED_ORIGINS must start with an explicit HTTPS production origin" ;;
esac
case "$origins" in
  *\**|*localhost*|*127.0.0.1*|*http://*) fail "CORS_ALLOWED_ORIGINS must contain explicit HTTPS production origins only" ;;
esac

cert_dir="${TLS_CERT_MOUNT:-/certs}"
[ -s "$cert_dir/fullchain.pem" ] || fail "TLS fullchain.pem is missing under TLS_CERT_DIR"
[ -s "$cert_dir/privkey.pem" ] || fail "TLS privkey.pem is missing under TLS_CERT_DIR"

echo "[preflight] Production environment, provider key and TLS certificate checks passed."
