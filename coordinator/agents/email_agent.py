"""
Node B: Email Agent.

Uses the shared vLLM endpoint (OpenAI-compatible) ONLY to turn the already-verified,
structured PR list into readable prose for the email body. The prompt is grounded and
constrained (temperature 0, explicit "use only the data given" instruction, and every
PR line is rendered deterministically below the LLM's intro so the reader always sees
ground truth regardless of what the model writes).
"""
import os
from openai import AsyncOpenAI

from mcp_client import call_tool
from state import GraphState

VLLM_BASE_URL = os.environ["VLLM_BASE_URL"]     # e.g. http://<ec2-ip>:8000/v1
VLLM_API_KEY = os.environ["VLLM_API_KEY"]
VLLM_MODEL = os.environ.get("VLLM_MODEL", "Qwen/Qwen3-7B-Instruct")

_client = AsyncOpenAI(base_url=VLLM_BASE_URL, api_key=VLLM_API_KEY)

SYSTEM_PROMPT = (
    "You write a two-to-three sentence plain-English intro for a status email about "
    "open GitHub pull requests. You will be given the exact, already-verified list of "
    "PRs as JSON. Use ONLY the PRs in that list — do not invent, omit, merge, or "
    "rename any of them, and do not state counts or details that aren't directly in "
    "the JSON. Do not repeat the individual PR list; a table of it will be appended "
    "after your intro automatically. Output only the intro text, no headers."
)


def _render_pr_table(summary: list[dict]) -> str:
    if not summary:
        return "No open pull requests."
    lines = [f"- {pr['title']} [{pr['status']}, {pr['age_days']}d old] — {pr['url']}"
             for pr in summary]
    return "\n".join(lines)


async def _draft_intro(repo_name: str, summary: list[dict]) -> str:
    import json
    resp = await _client.chat.completions.create(
        model=VLLM_MODEL,
        temperature=0,
        max_tokens=150,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps({"repo": repo_name, "pull_requests": summary})},
        ],
    )
    return resp.choices[0].message.content.strip()


async def run(state: GraphState, email_mcp_url: str) -> GraphState:
    if state.get("status") == "failed":
        return state  # short-circuit, GitHub Agent already failed

    repo_name = state["repo_name"]
    recipient = state["recipient_email"]
    summary = state.get("summary", [])

    try:
        intro = await _draft_intro(repo_name, summary)
    except Exception as e:
        # Degrade gracefully: still send the deterministic table even if the LLM call fails.
        intro = f"Open pull request summary for {repo_name}:"

    body = f"{intro}\n\n{_render_pr_table(summary)}"
    subject = f"Open PR summary — {repo_name} ({len(summary)} open)"

    try:
        result = await call_tool(
            email_mcp_url,
            "send_email",
            {"to": recipient, "subject": subject, "body": body},
        )
        return {**state, "status": result.get("status", "sent")}
    except Exception as e:
        return {**state, "status": "failed", "error": f"Email MCP call failed: {e}"}
