"""Shared state definition — mirrors the data contracts in the project spec exactly."""
from typing import TypedDict, Optional, List


class PRSummaryItem(TypedDict):
    title: str
    url: str
    status: str       # e.g. "open", "draft", "changes_requested"
    age_days: int


class GraphState(TypedDict, total=False):
    # Input
    repo_name: str
    recipient_email: str

    # Produced by Node A (GitHub Agent), consumed by Node B (Email Agent)
    summary: List[PRSummaryItem]

    # Output
    status: str        # "sent" | "failed"
    error: Optional[str]
