#!/usr/bin/env bash
# Builds and deploys the two MCP servers + coordinator to Cloud Run.
# Run from the repo root: ./deploy/deploy_all.sh
set -euo pipefail

: "${GCP_PROJECT:?Set GCP_PROJECT}"
: "${GCP_REGION:=us-central1}"
: "${GITHUB_PAT:?Set GITHUB_PAT (fine-grained, read-only, single-repo PAT)}"
: "${GMAIL_CLIENT_ID:?}"
: "${GMAIL_CLIENT_SECRET:?}"
: "${GMAIL_REFRESH_TOKEN:?}"
: "${VLLM_BASE_URL:?Set VLLM_BASE_URL, e.g. http://<ec2-ip>:8000/v1}"
: "${VLLM_API_KEY:?}"

gcloud config set project "$GCP_PROJECT"

echo "== 1/3: github-mcp =="
gcloud run deploy github-mcp \
  --source=./mcp-servers/github-mcp \
  --region="$GCP_REGION" \
  --no-allow-unauthenticated \
  --set-env-vars="GITHUB_PERSONAL_ACCESS_TOKEN=${GITHUB_PAT}" \
  --min-instances=0 --max-instances=3 --memory=512Mi

GITHUB_MCP_URL=$(gcloud run services describe github-mcp --region="$GCP_REGION" --format='value(status.url)')

echo "== 2/3: email-mcp =="
gcloud run deploy email-mcp \
  --source=./mcp-servers/email-mcp \
  --region="$GCP_REGION" \
  --no-allow-unauthenticated \
  --set-env-vars="GMAIL_CLIENT_ID=${GMAIL_CLIENT_ID},GMAIL_CLIENT_SECRET=${GMAIL_CLIENT_SECRET},GMAIL_REFRESH_TOKEN=${GMAIL_REFRESH_TOKEN}" \
  --min-instances=0 --max-instances=3 --memory=512Mi

EMAIL_MCP_URL=$(gcloud run services describe email-mcp --region="$GCP_REGION" --format='value(status.url)')

echo "== 3/3: coordinator =="
gcloud run deploy coordinator \
  --source=./coordinator \
  --region="$GCP_REGION" \
  --no-allow-unauthenticated \
  --set-env-vars="GITHUB_MCP_URL=${GITHUB_MCP_URL}/mcp,EMAIL_MCP_URL=${EMAIL_MCP_URL}/mcp,VLLM_BASE_URL=${VLLM_BASE_URL},VLLM_API_KEY=${VLLM_API_KEY}" \
  --min-instances=0 --max-instances=5 --memory=512Mi --timeout=65

COORDINATOR_URL=$(gcloud run services describe coordinator --region="$GCP_REGION" --format='value(status.url)')

# Let the coordinator's runtime service account invoke the two MCP services.
COORDINATOR_SA=$(gcloud run services describe coordinator --region="$GCP_REGION" --format='value(spec.template.spec.serviceAccountName)')
for svc in github-mcp email-mcp; do
  gcloud run services add-iam-policy-binding "$svc" \
    --region="$GCP_REGION" \
    --member="serviceAccount:${COORDINATOR_SA}" \
    --role="roles/run.invoker"
done

echo ""
echo "Deployed. Coordinator URL: $COORDINATOR_URL"
echo "Trigger with:"
echo "  COORDINATOR_URL=$COORDINATOR_URL python cli/run.py --repo owner/name --email you@example.com"
