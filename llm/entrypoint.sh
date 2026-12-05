#!/bin/sh
set -eu

SERVER_BIN="$(command -v llama-server 2>/dev/null || echo /app/llama-server)"
MODEL_PATH="${LLM_MODEL_PATH:-/models/qwen2.5-1.5b-instruct-q4_k_m.gguf}"
MODEL_ALIAS="${LLM_MODEL_ALIAS:-qwen2.5-1.5b-instruct}"
CTX_SIZE="${LLM_CTX_SIZE:-4096}"
PORT="${PORT:-8080}"

set -- \
    -m "$MODEL_PATH" \
    --alias "$MODEL_ALIAS" \
    --host 0.0.0.0 \
    --port "$PORT" \
    -c "$CTX_SIZE"

if [ -n "${LLM_THREADS:-}" ]; then
    set -- "$@" -t "$LLM_THREADS"
fi

if [ -n "${LLM_API_KEY:-}" ]; then
    set -- "$@" --api-key "$LLM_API_KEY"
fi

exec "$SERVER_BIN" "$@"
