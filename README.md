# agent-ops — GitHub PR Summarizer & Email Agent

> CLI-triggered pipeline: fetch open PRs from any GitHub repo, summarize them with an LLM, and email the digest — fully automated, self-hosted on AWS + GCP.

---

## Overview

**agent-ops** (Ops Agent v1) is a production-grade AI pipeline built on **LangGraph**, **FastAPI**, and the **MCP (Model Context Protocol)**. You run a single CLI command with a repo name and email address; the system:

1. Fetches all open PRs from GitHub via the **GitHub MCP server**
2. Summarizes them using a **self-hosted vLLM** (Qwen model on AWS EC2 spot) or any OpenAI-compatible endpoint
3. Emails the digest to the recipient via the **Gmail MCP server**
4. Returns in under 60 seconds (enforced by the eval harness)

The coordinator runs as a **private Cloud Run service** (authenticated via GCP identity tokens). The two MCP servers are also separate Cloud Run services — each doing exactly one job.

---

## Architecture

```
You
 │
 │  python cli/run.py --repo owner/repo --email you@example.com
 ▼
┌──────────────────────────────────────────────────────────────┐
│  CLI  (cli/run.py)                                           │
│  • Mints a GCP ID token                                      │
│  • POST /run → Coordinator Cloud Run service                 │
└─────────────────────┬────────────────────────────────────────┘
                      │  HTTPS (authenticated)
                      ▼
┌──────────────────────────────────────────────────────────────┐
│  Coordinator  (coordinator/)  — Cloud Run, private           │
│  LangGraph 2-node sequential graph:                          │
│                                                              │
│  [GitHub Agent] ──────────────────► [Email Agent]           │
│       │                                   │                  │
│  calls github-mcp                   calls email-mcp          │
│  to list open PRs                   to send Gmail digest     │
│  + vLLM to summarize                                         │
└──────────────────────────────────────────────────────────────┘
          │                                   │
          ▼                                   ▼
┌─────────────────────┐           ┌──────────────────────────┐
│  github-mcp         │           │  email-mcp               │
│  (Cloud Run, priv.) │           │  (Cloud Run, priv.)      │
│  Official GitHub    │           │  Custom Gmail send-only  │
│  MCP server         │           │  MCP server              │
└─────────────────────┘           └──────────────────────────┘

          │
          ▼
┌─────────────────────┐
│  vLLM on AWS EC2    │
│  g4dn.xlarge SPOT   │
│  Qwen3-7B-Instruct  │
│  port 8000 (priv.)  │
└─────────────────────┘
```

---

## Features

- ✅ **2-node LangGraph pipeline** — GitHub Agent → Email Agent, sequential and stateful
- ✅ **MCP protocol** — both tool servers use the official MCP SDK over HTTP (streamable)
- ✅ **GCP service-to-service auth** — all Cloud Run calls use ID tokens; nothing is publicly accessible
- ✅ **Self-hosted vLLM** — Qwen3-7B-Instruct on a spot `g4dn.xlarge` (~$0.15–0.30/hr)
- ✅ **Gmail send-only** — OAuth2 refresh-token-based, no IMAP, no inbox access
- ✅ **Fine-grained GitHub PAT** — read-only, single-repo scope
- ✅ **Eval harness** — checks PR count accuracy (no hallucinations), latency < 60s, and `status: sent`
- ✅ **One-command deploy** — `deploy/deploy_all.sh` builds + pushes all 3 Cloud Run services and wires IAM

---

## Project Structure

```
agent-ops/
│
├── cli/
│   ├── run.py                  # CLI entry point — triggers the pipeline over HTTP
│   └── requirements.txt        # requests, google-auth
│
├── coordinator/                # LangGraph coordinator — FastAPI on Cloud Run
│   ├── main.py                 # FastAPI app: POST /run endpoint
│   ├── graph.py                # 2-node StateGraph: github_agent → email_agent → END
│   ├── state.py                # Shared GraphState TypedDict (PRSummaryItem, inputs, outputs)
│   ├── mcp_client.py           # Async MCP HTTP client (service-to-service, ID token auth)
│   ├── agents/
│   │   ├── github_agent.py     # Node 1: fetch open PRs via github-mcp + summarize with vLLM
│   │   └── email_agent.py      # Node 2: format digest + send via email-mcp
│   ├── Dockerfile
│   └── requirements.txt        # fastapi, uvicorn, langgraph, mcp, openai, google-auth, pydantic
│
├── mcp-servers/
│   ├── github-mcp/             # Official GitHub MCP server, wrapped for Cloud Run HTTP
│   │   ├── Dockerfile
│   │   └── README.md           # GitHub PAT setup instructions
│   └── email-mcp/              # Custom Gmail send-only MCP server
│       ├── server.py           # MCP tool: send_email (Gmail OAuth2)
│       ├── Dockerfile
│       ├── requirements.txt    # mcp, google-auth, google-api-python-client
│       └── README.md           # Gmail OAuth consent flow instructions
│
├── aws/                        # Self-hosted vLLM on AWS EC2 Spot
│   ├── launch_spot.sh          # Launches g4dn.xlarge spot with vLLM via user_data
│   ├── user_data.sh            # EC2 bootstrap: installs vLLM, starts serving Qwen3-7B
│   └── README.md
│
├── eval/
│   ├── eval.py                 # Eval harness: accuracy + latency + status checks
│   └── requirements.txt
│
└── deploy/
    └── deploy_all.sh           # Builds + deploys all 3 Cloud Run services, wires IAM
```

---

## Prerequisites

| Requirement | Notes |
|---|---|
| GCP project | Cloud Run, Artifact Registry, IAM enabled |
| `gcloud` CLI | Authenticated (`gcloud auth login`) |
| AWS account | For self-hosted vLLM (optional — any OpenAI-compatible endpoint works) |
| GitHub fine-grained PAT | Read-only, single-repo scope — see `mcp-servers/github-mcp/README.md` |
| Gmail OAuth credentials | One-time consent flow — see `mcp-servers/email-mcp/README.md` |
| Python 3.11+ | For CLI and eval |

---

## Deployment (Step-by-Step)

### Step 1 — Launch vLLM on AWS EC2 Spot

```bash
cd aws
export AWS_REGION=us-east-1
export SUBNET_ID=subnet-xxxx
export SG_ID=sg-xxxx           # Allow inbound TCP 8000 from Cloud Run egress IPs only
export AMI_ID=ami-xxxx         # NVIDIA Deep Learning AMI (Ubuntu 22.04) for your region
export VLLM_API_KEY=your-secret-key
export MODEL=Qwen/Qwen3-7B-Instruct   # default

./launch_spot.sh
```

Note the resulting EC2 public IP — you'll need it as `VLLM_BASE_URL=http://<ec2-ip>:8000/v1`.

> **Finding the right AMI:** `aws ec2 describe-images --owners amazon --filters "Name=name,Values=Deep Learning*OSS*Ubuntu 22.04*" --query 'Images[*].[ImageId,Name,CreationDate]' --output table`

### Step 2 — Gmail OAuth (one-time)

Follow the instructions in `mcp-servers/email-mcp/README.md` to complete the OAuth consent flow and obtain:
- `GMAIL_CLIENT_ID`
- `GMAIL_CLIENT_SECRET`
- `GMAIL_REFRESH_TOKEN`

### Step 3 — GitHub PAT

Follow `mcp-servers/github-mcp/README.md` to create a **fine-grained, read-only, single-repo** PAT:
- `GITHUB_PAT`

### Step 4 — Deploy all Cloud Run services

```bash
export GCP_PROJECT=your-gcp-project-id
export GITHUB_PAT=ghp_...
export GMAIL_CLIENT_ID=...
export GMAIL_CLIENT_SECRET=...
export GMAIL_REFRESH_TOKEN=...
export VLLM_BASE_URL=http://<ec2-ip>:8000/v1
export VLLM_API_KEY=your-secret-key

./deploy/deploy_all.sh
```

This script builds and deploys three Cloud Run services:
- `github-mcp` — GitHub MCP server (private)
- `email-mcp` — Gmail MCP server (private)
- `coordinator` — LangGraph pipeline (private, authenticates callers via GCP ID token)

The coordinator URL is printed at the end. Save it.

### Step 5 — Run the pipeline

```bash
pip install -r cli/requirements.txt

COORDINATOR_URL=https://coordinator-xxxx-uc.a.run.app \
  python cli/run.py --repo octocat/Hello-World --email you@example.com
```

### Step 6 — Evaluate

```bash
pip install -r eval/requirements.txt

GITHUB_TOKEN=<read-only PAT for ground truth> \
  python eval/eval.py \
    --endpoint https://coordinator-xxxx-uc.a.run.app \
    --repo octocat/Hello-World \
    --repo pallets/flask \
    --repo psf/requests \
    --email you@example.com
```

Eval checks:
1. PR titles/counts match GitHub API ground truth (no hallucinations, none dropped)
2. End-to-end latency < 60 seconds
3. Coordinator returns `status: "sent"`

---

## API Reference

The coordinator exposes a single endpoint (private — requires GCP ID token):

### `POST /run`

**Request:**
```json
{
  "repo_name": "octocat/Hello-World",
  "recipient_email": "you@example.com"
}
```

**Response:**
```json
{
  "status": "sent",
  "error": null,
  "elapsed_seconds": 28.4,
  "summary": null
}
```

| Field | Description |
|---|---|
| `status` | `"sent"` on success, `"error"` on failure |
| `error` | Error message if status is `"error"`, otherwise null |
| `elapsed_seconds` | Wall-clock time for the full pipeline |
| `summary` | PR list (only populated when `debug=true`, for eval diffing) |

**Auth:** Requires `Authorization: Bearer <GCP_ID_TOKEN>` header. The CLI fetches this automatically via `google.oauth2.id_token`.

---

## Environment Variables Reference

### Coordinator (set via Cloud Run secrets / env)

| Variable | Required | Description |
|---|---|---|
| `GITHUB_MCP_URL` | ✅ | Internal URL of the github-mcp Cloud Run service |
| `EMAIL_MCP_URL` | ✅ | Internal URL of the email-mcp Cloud Run service |
| `VLLM_BASE_URL` | ✅ | vLLM OpenAI-compatible base URL (e.g. `http://<ec2-ip>:8000/v1`) |
| `VLLM_API_KEY` | ✅ | API key for the vLLM server |

### CLI

| Variable | Required | Description |
|---|---|---|
| `COORDINATOR_URL` | ✅ | Cloud Run URL of the coordinator service |

### Eval

| Variable | Required | Description |
|---|---|---|
| `GITHUB_TOKEN` | ✅ | Read-only GitHub PAT for fetching ground-truth PR data |
| `COORDINATOR_URL` | ✅ | Cloud Run URL of the coordinator (can also pass via `--endpoint`) |

---

## How the Graph Works

```python
# coordinator/graph.py
graph = StateGraph(GraphState)
graph.add_node("github_agent", github_agent.run)   # Node 1: fetch + summarize PRs
graph.add_node("email_agent",  email_agent.run)    # Node 2: send email digest
graph.set_entry_point("github_agent")
graph.add_edge("github_agent", "email_agent")
graph.add_edge("email_agent", END)
```

**GraphState fields:**
- `repo_name` — input: GitHub `owner/repo`
- `recipient_email` — input: email address to send to
- `pr_summaries` — output of Node 1: list of `PRSummaryItem` (title, url, status, age_days)
- `email_sent` — output of Node 2: boolean confirmation

**Node 1 — GitHub Agent (`github_agent.py`):**
- Calls `github-mcp` via MCP SDK to list open PRs
- Passes PR data to vLLM (OpenAI-compatible chat completions) to generate a human-readable summary
- Writes `pr_summaries` to graph state

**Node 2 — Email Agent (`email_agent.py`):**
- Reads `pr_summaries` from state
- Formats a digest email (subject + HTML/text body)
- Calls `email-mcp` via MCP SDK to invoke the `send_email` tool
- Writes `email_sent: true` to state

---

## MCP Servers

### github-mcp

The **official GitHub MCP server** (open-sourced by GitHub), containerized and wrapped for Cloud Run HTTP. Exposes GitHub API tools (list PRs, get PR details, etc.) over the MCP streamable-HTTP protocol.

- Auth: requires `GITHUB_PAT` (fine-grained, read-only)
- Cloud Run: `--no-allow-unauthenticated` (only the coordinator can call it)

### email-mcp

A **custom, send-only Gmail MCP server** (`mcp-servers/email-mcp/server.py`). Exposes a single `send_email` tool that sends via the Gmail API using an OAuth2 refresh token.

- Auth: `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`
- Send-only: no inbox/read access required
- Cloud Run: `--no-allow-unauthenticated`

---

## Dependencies

### Coordinator (`coordinator/requirements.txt`)

| Package | Purpose |
|---|---|
| `fastapi>=0.111.0` | HTTP server (`POST /run` endpoint) |
| `uvicorn[standard]>=0.30.0` | ASGI server |
| `langgraph>=0.2.0` | 2-node sequential state graph |
| `mcp>=1.6.0` | MCP SDK — calls tool servers over HTTP |
| `openai>=1.40.0` | vLLM client (OpenAI-compatible API) |
| `google-auth>=2.34.0` | Service-to-service ID token auth |
| `pydantic` | Request/response models |

### CLI / Eval (`cli/requirements.txt`, `eval/requirements.txt`)

| Package | Purpose |
|---|---|
| `requests` | HTTP calls to coordinator |
| `google-auth` | GCP ID token for authenticated Cloud Run calls |

---

## License

No license file is currently present in this repository. All rights reserved by the author unless otherwise stated.
