# AWS: vLLM model serving (g4dn.xlarge spot)

Serves Qwen3-7B-Instruct (swap to `meta-llama/Llama-3.3-8B-Instruct` via `MODEL=`) through
vLLM's OpenAI-compatible API, on a single spot GPU instance to keep this near-zero cost.

## Steps
1. Look up the current Deep Learning AMI id for your region:
   ```
   aws ec2 describe-images --owners amazon \
     --filters "Name=name,Values=Deep Learning*OSS*Ubuntu 22.04*" \
     --query 'Images[*].[ImageId,Name,CreationDate]' --output table
   ```
2. Create/confirm a security group that allows inbound TCP 8000 **only** from your GCP egress
   range (Cloud Run's outbound IPs, or better, a static NAT/PrivateLink you control) — not the
   open internet. Port 22 for your own IP if you need to debug.
3. Run:
   ```
   AWS_REGION=us-east-1 \
   SUBNET_ID=subnet-xxxx \
   SG_ID=sg-xxxx \
   AMI_ID=ami-xxxx \
   VLLM_API_KEY=$(openssl rand -hex 32) \
   ./launch_spot.sh
   ```
4. Wait ~3-5 min for boot + model download, then confirm:
   ```
   curl http://<instance-ip>:8000/v1/models -H "Authorization: Bearer $VLLM_API_KEY"
   ```
5. Store `http://<instance-ip>:8000/v1` and `VLLM_API_KEY` as Cloud Run env vars /
   Secret Manager entries for the coordinator service (see `../deploy/deploy_all.sh`).

## Notes on cost & reliability
- Spot can be reclaimed with a 2-minute warning. For v1 (a CLI-triggered batch job, not
  always-on traffic), this is an acceptable tradeoff for near-zero cost. If a run fails because
  the spot instance was reclaimed mid-run, the coordinator should surface `status: "failed"` and
  the CLI can be retried — there's no persistent state to corrupt.
- For anything closer to production SLAs, consider a spot fleet with a fallback on-demand
  instance, or move to a managed endpoint at that point (out of scope for v1's cost target).
- `g4dn.xlarge` (1x T4, 16GB VRAM) comfortably fits a 7-8B model at fp16/bf16 with room for
  an 8k context window; this is why the model choices in the brief were capped there.
