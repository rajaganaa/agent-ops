"""
2-node sequential LangGraph: GitHub Agent -> Email Agent, per the project's
sequential-pattern architecture.
"""
import os
from functools import partial

from langgraph.graph import StateGraph, END

from state import GraphState
from agents import github_agent, email_agent

GITHUB_MCP_URL = os.environ["GITHUB_MCP_URL"]
EMAIL_MCP_URL = os.environ["EMAIL_MCP_URL"]


def build_graph():
    graph = StateGraph(GraphState)

    graph.add_node("github_agent", partial(github_agent.run, github_mcp_url=GITHUB_MCP_URL))
    graph.add_node("email_agent", partial(email_agent.run, email_mcp_url=EMAIL_MCP_URL))

    graph.set_entry_point("github_agent")
    graph.add_edge("github_agent", "email_agent")
    graph.add_edge("email_agent", END)

    return graph.compile()


_compiled = None


def get_graph():
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    return _compiled


async def run_once(repo_name: str, recipient_email: str, return_summary: bool = False) -> dict:
    graph = get_graph()
    result = await graph.ainvoke({
        "repo_name": repo_name,
        "recipient_email": recipient_email,
    })
    # Only return the fields in the documented output contract, plus an optional
    # debug-only `summary` echo (used by eval.py to diff against GitHub ground truth).
    out = {
        "status": result.get("status", "failed"),
        **({"error": result["error"]} if result.get("error") else {}),
    }
    if return_summary:
        out["summary"] = result.get("summary", [])
    return out
