#!/usr/bin/env bash
# Runs on first boot of the g4dn.xlarge spot instance (Deep Learning AMI, GPU, Ubuntu 22.04).
# Installs vLLM and serves the model as an OpenAI-compatible API on :8000, as a systemd service.
set -euo pipefail

MODEL="${MODEL:-Qwen/Qwen3-7B-Instruct}"
VLLM_API_KEY="${VLLM_API_KEY:-changeme-set-a-real-key}"

apt-get update -y
apt-get install -y python3.10-venv

python3 -m venv /opt/vllm-env
source /opt/vllm-env/bin/activate
pip install --upgrade pip
pip install vllm

cat > /etc/systemd/system/vllm.service << UNIT
[Unit]
Description=vLLM OpenAI-compatible server
After=network.target

[Service]
Type=simple
Environment=VLLM_API_KEY=${VLLM_API_KEY}
ExecStart=/opt/vllm-env/bin/vllm serve ${MODEL} \
  --port 8000 \
  --api-key ${VLLM_API_KEY} \
  --gpu-memory-utilization 0.90 \
  --max-model-len 8192 \
  --dtype auto
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable vllm
systemctl start vllm
