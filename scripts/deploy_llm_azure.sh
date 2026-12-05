#!/usr/bin/env bash
set -euo pipefail

# Deploy Qanun Pulse llama.cpp inference engine to Azure Container Apps (CPU, scale-to-zero).
# Pulls ghcr.io/ggml-org/llama.cpp:server directly on Azure (no ACR required, works on Azure for Students).
#
# Usage:
#   LOCATION=germanywestcentral ./scripts/deploy_llm_azure.sh

RESOURCE_GROUP="${RESOURCE_GROUP:-qanun-pulse-rg}"
LOCATION="${LOCATION:-germanywestcentral}"
ACA_ENV="${ACA_ENV:-qanun-env}"
LLM_APP_NAME="${LLM_APP_NAME:-qanun-llm}"
LLAMA_IMAGE="${LLAMA_IMAGE:-ghcr.io/ggml-org/llama.cpp:server}"
HF_REPO="${HF_REPO:-Qwen/Qwen2.5-1.5B-Instruct-GGUF}"
HF_FILE="${HF_FILE:-qwen2.5-1.5b-instruct-q4_k_m.gguf}"
LLM_MODEL="${LLM_MODEL:-qwen2.5-1.5b-instruct}"
LLM_CTX_SIZE="${LLM_CTX_SIZE:-4096}"
LLM_API_KEY="${LLM_API_KEY:-}"
CPU="${CPU:-2.0}"
MEMORY="${MEMORY:-4.0Gi}"

if ! command -v az >/dev/null 2>&1; then
  echo "Error: Azure CLI (az) is not installed." >&2
  exit 1
fi

if ! az account show >/dev/null 2>&1; then
  echo "Error: Not logged into Azure. Run 'az login' first." >&2
  exit 1
fi

if [ -z "$LLM_API_KEY" ]; then
  LLM_API_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
  echo "Generated LLM_API_KEY (save this for your .env file)."
fi

echo "==> Registering required Azure providers (waiting until Registered)..."
for ns in Microsoft.App Microsoft.OperationalInsights; do
  az provider register --namespace "$ns" --wait >/dev/null
done

echo "==> Ensuring resource group '$RESOURCE_GROUP' exists in '$LOCATION'..."
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" -o none

echo "==> Ensuring Container Apps extension and environment '$ACA_ENV'..."
az extension add --name containerapp --upgrade -y >/dev/null 2>&1 || true
if ! az containerapp env show --name "$ACA_ENV" --resource-group "$RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp env create --name "$ACA_ENV" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" -o none
fi

ENV_VARS=(
  "LLAMA_API_KEY=secretref:llm-api-key"
  "LLAMA_ARG_HOST=0.0.0.0"
  "LLAMA_ARG_PORT=8080"
  "LLAMA_ARG_HF_REPO=${HF_REPO}"
  "LLAMA_ARG_HF_FILE=${HF_FILE}"
  "LLAMA_ARG_ALIAS=${LLM_MODEL}"
  "LLAMA_ARG_CTX_SIZE=${LLM_CTX_SIZE}"
)

echo "==> Deploying '$LLM_APP_NAME' to Azure Container Apps (CPU=$CPU, RAM=$MEMORY, min-replicas=0)..."
if az containerapp show --name "$LLM_APP_NAME" --resource-group "$RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp secret set \
    --name "$LLM_APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --secrets "llm-api-key=${LLM_API_KEY}" -o none
  az containerapp update \
    --name "$LLM_APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --image "$LLAMA_IMAGE" \
    --cpu "$CPU" \
    --memory "$MEMORY" \
    --min-replicas 0 \
    --max-replicas 1 \
    --set-env-vars "${ENV_VARS[@]}" -o none
else
  az containerapp create \
    --name "$LLM_APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --environment "$ACA_ENV" \
    --image "$LLAMA_IMAGE" \
    --target-port 8080 \
    --ingress external \
    --cpu "$CPU" \
    --memory "$MEMORY" \
    --min-replicas 0 \
    --max-replicas 1 \
    --secrets "llm-api-key=${LLM_API_KEY}" \
    --env-vars "${ENV_VARS[@]}" -o none
fi

FQDN="$(az containerapp show --name "$LLM_APP_NAME" --resource-group "$RESOURCE_GROUP" --query properties.configuration.ingress.fqdn -o tsv)"

echo ""
echo "Deployment complete!"
echo "Add these values to your .env file to connect Qanun Pulse remotely:"
echo "  LLM_BASE_URL=https://${FQDN}/v1"
echo "  LLM_API_KEY=${LLM_API_KEY}"
echo "  LLM_MODEL=${LLM_MODEL}"
