"""
Custom Email MCP server. Send-only Gmail access via a refresh token scoped to
gmail.send only (never gmail.modify / gmail.readonly / full mailbox access).

Exposes a single tool, send_email, over MCP's streamable-http transport so it
runs on Cloud Run.
"""
import base64
import os
from email.mime.text import MIMEText

from mcp.server.fastmcp import FastMCP
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

mcp = FastMCP("email-mcp", stateless_http=True)

REQUIRED_ENV = [
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "GMAIL_REFRESH_TOKEN",
]


def _get_gmail_service():
    missing = [k for k in REQUIRED_ENV if not os.environ.get(k)]
    if missing:
        raise RuntimeError(f"Missing required env vars: {missing}")

    creds = Credentials(
        token=None,
        refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
        client_id=os.environ["GMAIL_CLIENT_ID"],
        client_secret=os.environ["GMAIL_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=["https://www.googleapis.com/auth/gmail.send"],
    )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


@mcp.tool()
def send_email(to: str, subject: str, body: str) -> dict:
    """
    Send a single plain-text email via Gmail (send-only scope; cannot read
    or modify the mailbox). Returns {"status": "sent", "message_id": ...}
    on success, raises on failure so the caller can catch and report
    {"status": "failed", "error": ...}.
    """
    service = _get_gmail_service()
    message = MIMEText(body)
    message["to"] = to
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return {"status": "sent", "message_id": sent.get("id")}


if __name__ == "__main__":
    # streamable-http binds to PORT for Cloud Run; FastMCP reads it from env.
    mcp.settings.port = int(os.environ.get("PORT", "8080"))
    mcp.settings.host = "0.0.0.0"
    mcp.run(transport="streamable-http")
