#!/usr/bin/env bash
# Launches a g4dn.xlarge SPOT instance that serves an LLM via vLLM (OpenAI-compatible API, port 8000).
# Prereqs: AWS CLI configured, a VPC/subnet, and an existing EC2 key pair.
#
# Usage:
#   AWS_REGION=us-east-1 SUBNET_ID=subnet-xxxx VLLM_API_KEY=some-secret ./launch_spot.sh
set -euo pipefail

AWS_REGION="${AWS_REGION:-us-east-1}"
SUBNET_ID="${SUBNET_ID:?Set SUBNET_ID to an existing subnet}"
KEY_NAME="${KEY_NAME:-ops-agent-key}"
INSTANCE_TYPE="g4dn.xlarge"
SPOT_MAX_PRICE="${SPOT_MAX_PRICE:-0.25}"   # on-demand price for g4dn.xlarge is ~$0.526/hr; spot is typically 40-70% cheaper
VLLM_API_KEY="${VLLM_API_KEY:?Set VLLM_API_KEY}"
MODEL="${MODEL:-Qwen/Qwen3-7B-Instruct}"

# NVIDIA Deep Learning AMI (GPU, PyTorch, Ubuntu 22.04). Verify the current AMI id for your region:
# aws ec2 describe-images --owners amazon --filters "Name=name,Values=Deep Learning*OSS*Ubuntu 22.04*" --query 'Images[*].[ImageId,Name,CreationDate]' --output table
AMI_ID="${AMI_ID:?Set AMI_ID (look up the current Deep Learning AMI for your region)}"

SG_ID="${SG_ID:?Set SG_ID to a security group that allows inbound TCP 8000 from your Cloud Run egress IPs / VPC only}"

USER_DATA_B64=$(base64 -w0 "$(dirname "$0")/user_data.sh")

aws ec2 request-spot-instances \
  --region "$AWS_REGION" \
  --instance-count 1 \
  --type "one-time" \
  --spot-price "$SPOT_MAX_PRICE" \
  --launch-specification "$(cat << JSON
{
  "ImageId": "${AMI_ID}",
  "InstanceType": "${INSTANCE_TYPE}",
  "KeyName": "${KEY_NAME}",
  "SubnetId": "${SUBNET_ID}",
  "SecurityGroupIds": ["${SG_ID}"],
  "UserData": "${USER_DATA_B64}",
  "BlockDeviceMappings": [
    {"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 100, "VolumeType": "gp3"}}
  ]
}
JSON
)"

echo ""
echo "Spot request submitted. Poll status with:"
echo "  aws ec2 describe-spot-instance-requests --region $AWS_REGION"
echo ""
echo "Once fulfilled, find the public/private IP and set that as VLLM_BASE_URL"
echo "(e.g. http://<ip>:8000/v1) for the coordinator. Restrict SG_ID to only allow"
echo "inbound :8000 from your GCP Cloud Run static egress IP range or a VPN/PrivateLink,"
echo "never 0.0.0.0/0 — this endpoint has no auth beyond VLLM_API_KEY."
