# GitHub MCP server (Cloud Run)

Runs the official `@modelcontextprotocol/server-github` package, exposed over SSE via
`supergateway` since Cloud Run needs HTTP, not stdio.

## Auth
Set `GITHUB_PERSONAL_ACCESS_TOKEN` as a Cloud Run secret. Generate a **fine-grained PAT**:
- Resource owner: your account/org
- Repository access: "Only select repositories" -> the single repo this agent targets
- Permissions: **Pull requests: Read-only**, **Metadata: Read-only**, nothing else
  (no write scopes at all — v1 is read-only by design)

## Tools exposed
The upstream server exposes several GitHub tools; the coordinator's GitHub Agent only calls
`list_pull_requests` (or `search_issues` filtered to `is:pr is:open repo:<name>`). It ignores
every other tool exposed by the server — the PAT scope is the real enforcement boundary, not
tool selection, since a fine-grained read-only PAT can't perform writes even if a tool call
were attempted.

## Build & test locally
```
docker build -t github-mcp .
docker run -p 8080:8080 -e GITHUB_PERSONAL_ACCESS_TOKEN=$GH_PAT github-mcp
curl -N http://localhost:8080/sse   # should open an SSE stream
```
