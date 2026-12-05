FROM ghcr.io/ggml-org/llama.cpp:server

USER root

# Install curl and CA certificates on either Debian or Alpine base images
RUN (command -v apt-get >/dev/null 2>&1 && apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*) \
    || (command -v apk >/dev/null 2>&1 && apk add --no-cache curl ca-certificates)

ARG MODEL_URL="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf"
ARG MODEL_FILE="qwen2.5-1.5b-instruct-q4_k_m.gguf"

RUN mkdir -p /models && \
    curl -fsSL -o "/models/${MODEL_FILE}" "${MODEL_URL}"

COPY llm/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENV LLM_MODEL_PATH="/models/${MODEL_FILE}" \
    LLM_MODEL_ALIAS="qwen2.5-1.5b-instruct" \
    LLM_CTX_SIZE="4096" \
    PORT="8080"

EXPOSE 8080

ENTRYPOINT ["/entrypoint.sh"]
