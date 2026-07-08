"""
Node A: GitHub Agent.

Deliberately does NOT ask the LLM to produce the PR list itself — the list is built
directly and deterministically from the GitHub API response (via the GitHub MCP
server). This is the main defense against the eval's "no hallucinated PRs" bar: an
LLM summarizing raw API JSON can drop, invent, or mis-title PRs, but a field-mapping
over structured data cannot.
"""
from datetime import datetime, timezone

from mcp_client import call_tool
from state import GraphState, PRSummaryItem

GITHUB_MCP_URL_TOOL = "list_pull_requests"


def _age_days(created_at_iso: str) -> int:
    created = datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - created).days


async def run(state: GraphState, github_mcp_url: str) -> GraphState:
    repo_name = state["repo_name"]
    if "/" not in repo_name:
        return {**state, "status": "failed",
                "error": f"repo_name must be 'owner/repo', got {repo_name!r}"}
    owner, repo = repo_name.split("/", 1)

    try:
        result = await call_tool(
            github_mcp_url,
            GITHUB_MCP_URL_TOOL,
            {"owner": owner, "repo": repo, "state": "open"},
        )
    except Exception as e:
        return {**state, "status": "failed", "error": f"GitHub MCP call failed: {e}"}

    prs = result.get("pull_requests", result if isinstance(result, list) else [])

    summary: list[PRSummaryItem] = []
    for pr in prs:
        try:
            summary.append(PRSummaryItem(
                title=pr["title"],
                url=pr["html_url"],
                status="draft" if pr.get("draft") else pr.get("state", "open"),
                age_days=_age_days(pr["created_at"]),
            ))
        except KeyError as e:
            # Skip malformed entries rather than guessing missing fields.
            continue

    return {**state, "summary": summary}
