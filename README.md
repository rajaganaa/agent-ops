# Ops Agent v1 — GitHub PR Summarizer & Email Agent

CLI-triggered pipeline: fetch open PRs from one GitHub repo, summarize, email them.

## Layout
```
aws/                  vLLM model serving (spot g4dn.xlarge)
mcp-servers/
  github-mcp/          Official GitHub MCP server, wrapped for Cloud Run HTTP
  email-mcp/            Custom Gmail send-only MCP server
coordinator/           LangGraph 2-node sequential graph (FastAPI on Cloud Run)
cli/run.py              CLI trigger
eval/eval.py            Eval harness (3 repos, latency, hallucination check)
deploy/deploy_all.sh     Builds + deploys everything to Cloud Run, wires IAM
```

## Deploy order
1. **AWS** — bring up vLLM first: see `aws/README.md`. Note the resulting
   `VLLM_BASE_URL` and `VLLM_API_KEY`.
2. **Gmail OAuth** — do the one-time consent flow described in
   `mcp-servers/email-mcp/README.md` to get `GMAIL_REFRESH_TOKEN`.
3. **GitHub PAT** — create the fine-grained, read-only, single-repo PAT described in
   `mcp-servers/github-mcp/README.md`.
4. **Deploy to Cloud Run**:
   ```
   export GCP_PROJECT=my-project
   export GITHUB_PAT=...
   export GMAIL_CLIENT_ID=... GMAIL_CLIENT_SECRET=... GMAIL_REFRESH_TOKEN=...
   export VLLM_BASE_URL=http://<ec2-ip>:8000/v1 VLLM_API_KEY=...
   ./deploy/deploy_all.sh
   ```
5. **Run it**:
   ```
   pip install -r cli/requirements.txt
   COORDINATOR_URL=<printed by deploy_all.sh> \
     python cli/run.py --repo octocat/Hello-World --email you@example.com
   ```
6. **Eval it**:
   ```
   pip install -r eval/requirements.txt
   GITHUB_TOKEN=<a read-only PAT for ground truth, can be a different token>
   python eval/eval.py --endpoint <coordinator url> \
     --repo owner1/repo1 --repo owner2/repo2 --repo owner3/repo3 \
     --email you@example.com
   ```

## Design notes worth knowing before you extend this

- **Why the PR list is never LLM-generated.** The GitHub Agent builds `summary`
  as a direct field-mapping over the GitHub API response — no LLM in that path.
  The LLM only writes the intro paragraph in the email, from the *already-built*
  list, at temperature 0, with an explicit "don't invent/omit/rename" instruction,
  and the deterministic table is appended below it regardless of what the model
  writes. This is the main lever for the eval's "no hallucinated PRs" requirement;
  loosening it (e.g. having the LLM read raw PR JSON and write the whole email
  freeform) reintroduces that risk.
- **Auth model.** All three Cloud Run services are private
  (`--no-allow-unauthenticated`); calls between them use GCP identity tokens, and
  the CLI does the same to reach the coordinator. The GitHub PAT is read-only and
  scoped to one repo; the Gmail credential is send-only. Nothing in this design can
  write to GitHub or read/delete mail, even if a prompt injection made it into
  a PR title or body.
- **Latency budget.** `/run` enforces a 55s internal timeout (5s under the 60s
  target) and returns `status: "failed"` rather than hanging. The two slowest
  legs are the GitHub API round trip (fast, seconds) and the vLLM call for the
  email intro (bounded to `max_tokens=150`); the GitHub list itself is never
  passed through the LLM, which also helps latency, not just accuracy.
- **Cost.** The only always-could-cost-money resource is the spot GPU instance,
  and even that only runs while you keep it up — nothing here uses Vertex AI or
  a paid hosted model. Cloud Run services scale to zero between runs.
- **What's deliberately NOT here (v2):** WhatsApp trigger, RAG/document context,
  multi-tenant credentials, or any write/auto-commit action back to GitHub.
