# Deploying the LLM Inference Engine on Azure (Student Account)

Qanun Pulse uses `llama.cpp` (`ghcr.io/ggml-org/llama.cpp:server`) with **Qwen2.5-1.5B-Instruct (Q4_K_M, ~1.04 GiB)**.

Because Azure for Students subscriptions normally lack GPU quota, disable ACR Tasks, and have a limited credit budget:
- The deployment runs on **Azure Container Apps** (CPU, `--min-replicas 0` scale-to-zero when idle).
- Azure pulls `ghcr.io/ggml-org/llama.cpp:server` directly from `ghcr.io`, and `llama-server` downloads the GGUF directly inside Azure via `LLAMA_ARG_HF_REPO` / `LLAMA_ARG_HF_FILE` — avoiding ACR costs and slow local uploads.
- Access is protected with `LLAMA_API_KEY` stored as a Container App secret.

## 1. Check allowed regions for your student subscription

```bash
az login
az policy assignment list --query "[].parameters.listOfAllowedLocations.value" -o json
```

Pick an allowed region that supports Container Apps (for example `germanywestcentral`, `austriaeast`, `uaenorth`, or `switzerlandnorth`).

## 2. Deploy the inference container

```bash
chmod +x scripts/deploy_llm_azure.sh
LOCATION=germanywestcentral ./scripts/deploy_llm_azure.sh
```

What this does:
1. Registers `Microsoft.App` and `Microsoft.OperationalInsights`.
2. Creates a resource group and Azure Container Apps environment.
3. Deploys `qanun-llm` (`ghcr.io/ggml-org/llama.cpp:server`) with `2.0` vCPU, `4.0Gi` RAM, external HTTPS ingress on port `8080`, `min-replicas=0`, `max-replicas=1`, and `LLAMA_API_KEY` stored as a secret.

(For local-only testing with Docker, [llm/Dockerfile](file:///run/media/mohamed/D-Storage/Myprojects/qanon/Qanon-Pulse/llm/Dockerfile) is still available via `docker compose --profile local-llm up -d`.)

## 3. Connect your local Qanun Pulse project remotely

Copy the printed values into `.env`:

```env
LLM_BASE_URL=https://<your-app-fqdn>/v1
LLM_API_KEY=<your-generated-key>
LLM_MODEL=qwen2.5-1.5b-instruct
```

Restart the dashboard so it picks up the new `.env` values (without starting a local `llm` container):

```bash
docker compose up -d --build dashboard
```

If you have not exported `dashboard/data/*.csv` yet, trigger `qanun_pulse_pipeline` in Airflow (`http://localhost:8081`) so `documents.csv`, `versions.csv`, `relations.csv`, `metrics.csv`, and `articles.csv` exist for the AI Assistant.

## 4. Verify the remote endpoint

```bash
curl -fsS -H "Authorization: Bearer $LLM_API_KEY" \
  "https://<your-app-fqdn>/v1/models"
```

Note: When scaled to zero (`--min-replicas 0`), the first request after idle takes ~15–45 seconds to wake up and load the GGUF model.

## 5. Cleanup

To delete all Azure resources created by the script:

```bash
az group delete --name qanun-pulse-rg --yes --no-wait
```
