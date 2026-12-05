#!/usr/bin/env bash
set -euo pipefail

# Build and deploy the Qanun Pulse Streamlit dashboard to Azure Container Apps via ACR Basic.
# Reads LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL from .env if not already set in the environment.
#
# Usage:
#   ./scripts/deploy_dashboard_azure.sh

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "${ROOT_DIR}/.env"
  set +a
fi

RESOURCE_GROUP="${RESOURCE_GROUP:-qanun-pulse-rg}"
LOCATION="${LOCATION:-germanywestcentral}"
ACR_NAME="${ACR_NAME:-}"
ACA_ENV="${ACA_ENV:-qanun-env}"
DASHBOARD_APP_NAME="${DASHBOARD_APP_NAME:-qanun-dashboard}"
IMAGE_NAME="${IMAGE_NAME:-qanun-dashboard}"
IMAGE_TAG="${IMAGE_TAG:-v1}"
LLM_BASE_URL="${LLM_BASE_URL:-}"
LLM_API_KEY="${LLM_API_KEY:-}"
LLM_MODEL="${LLM_MODEL:-qwen2.5-1.5b-instruct}"
CPU="${CPU:-0.25}"
MEMORY="${MEMORY:-0.5Gi}"

if ! command -v az >/dev/null 2>&1; then
  echo "Error: Azure CLI (az) is not installed." >&2
  exit 1
fi

if ! az account show >/dev/null 2>&1; then
  echo "Error: Not logged into Azure. Run 'az login' first." >&2
  exit 1
fi

for csv in documents.csv versions.csv relations.csv metrics.csv; do
  if [ ! -f "${ROOT_DIR}/dashboard/data/${csv}" ]; then
    echo "Error: Missing ${ROOT_DIR}/dashboard/data/${csv}. Run the Airflow pipeline first." >&2
    exit 1
  fi
done

if [ -z "$LLM_BASE_URL" ] || [ -z "$LLM_API_KEY" ]; then
  echo "Error: LLM_BASE_URL and LLM_API_KEY must be set (in environment or .env)." >&2
  exit 1
fi

if [ -z "$ACR_NAME" ]; then
  SUB_HASH="$(az account show --query id -o tsv | tr -d '-' | cut -c1-8)"
  ACR_NAME="qanunacr${SUB_HASH}"
fi

echo "==> Registering required Azure providers..."
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry; do
  az provider register --namespace "$ns" --wait >/dev/null
done

echo "==> Ensuring resource group '$RESOURCE_GROUP' exists in '$LOCATION'..."
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" -o none

echo "==> Ensuring Azure Container Registry '$ACR_NAME' (Basic) exists..."
if ! az acr show --resource-group "$RESOURCE_GROUP" --name "$ACR_NAME" >/dev/null 2>&1; then
  az acr create --resource-group "$RESOURCE_GROUP" --name "$ACR_NAME" --sku Basic --location "$LOCATION" -o none
fi
az acr update --name "$ACR_NAME" --admin-enabled true -o none

ACR_USER="$(az acr credential show --name "$ACR_NAME" --query "username" -o tsv)"
ACR_PASS="$(az acr credential show --name "$ACR_NAME" --query "passwords[0].value" -o tsv)"
FULL_IMAGE="${ACR_NAME}.azurecr.io/${IMAGE_NAME}:${IMAGE_TAG}"

echo "==> Building dashboard image locally and pushing to ACR ($FULL_IMAGE)..."
docker build -f "${ROOT_DIR}/dashboard/Dockerfile" -t "$FULL_IMAGE" "$ROOT_DIR"

DOCKER_SOCKET="$(docker context inspect --format '{{.Endpoints.docker.Host}}')"
DOCKER_TMP_CFG="$(mktemp -d)"
trap 'rm -rf "$DOCKER_TMP_CFG"' EXIT
printf '{"auths":{}}\n' > "${DOCKER_TMP_CFG}/config.json"
echo "$ACR_PASS" | DOCKER_HOST="$DOCKER_SOCKET" DOCKER_CONFIG="$DOCKER_TMP_CFG" docker login "${ACR_NAME}.azurecr.io" -u "$ACR_USER" --password-stdin
DOCKER_HOST="$DOCKER_SOCKET" DOCKER_CONFIG="$DOCKER_TMP_CFG" docker push "$FULL_IMAGE"

echo "==> Ensuring Container Apps extension and environment '$ACA_ENV'..."
az extension add --name containerapp --upgrade -y >/dev/null 2>&1 || true
if ! az containerapp env show --name "$ACA_ENV" --resource-group "$RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp env create --name "$ACA_ENV" --resource-group "$RESOURCE_GROUP" --location "$LOCATION" -o none
fi

ENV_VARS=(
  "LLM_BASE_URL=${LLM_BASE_URL}"
  "LLM_API_KEY=secretref:llm-api-key"
  "LLM_MODEL=${LLM_MODEL}"
)

echo "==> Deploying '$DASHBOARD_APP_NAME' to Azure Container Apps (CPU=$CPU, RAM=$MEMORY, min-replicas=0)..."
if az containerapp show --name "$DASHBOARD_APP_NAME" --resource-group "$RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp secret set \
    --name "$DASHBOARD_APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --secrets "llm-api-key=${LLM_API_KEY}" -o none
  az containerapp update \
    --name "$DASHBOARD_APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --image "$FULL_IMAGE" \
    --cpu "$CPU" \
    --memory "$MEMORY" \
    --min-replicas 0 \
    --max-replicas 1 \
    --set-env-vars "${ENV_VARS[@]}" -o none
else
  az containerapp create \
    --name "$DASHBOARD_APP_NAME" \
    --resource-group "$RESOURCE_GROUP" \
    --environment "$ACA_ENV" \
    --image "$FULL_IMAGE" \
    --registry-server "${ACR_NAME}.azurecr.io" \
    --registry-username "$ACR_USER" \
    --registry-password "$ACR_PASS" \
    --target-port 8501 \
    --ingress external \
    --cpu "$CPU" \
    --memory "$MEMORY" \
    --min-replicas 0 \
    --max-replicas 1 \
    --secrets "llm-api-key=${LLM_API_KEY}" \
    --env-vars "${ENV_VARS[@]}" -o none
fi

FQDN="$(az containerapp show --name "$DASHBOARD_APP_NAME" --resource-group "$RESOURCE_GROUP" --query properties.configuration.ingress.fqdn -o tsv)"

echo ""
echo "Dashboard deployment complete!"
echo "Live URL: https://${FQDN}"
