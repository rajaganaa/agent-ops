"""
Thin helpers for calling tools on the two MCP servers over HTTP from Cloud Run.
Uses the official `mcp` Python SDK client. Both servers are internal Cloud Run
services (--no-allow-unauthenticated); calls carry a GCP-signed ID token.
"""
import os
import json
from contextlib import asynccontextmanager

import google.auth.transport.requests
import google.oauth2.id_token
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

GITHUB_MCP_URL = os.environ["GITHUB_MCP_URL"]   # e.g. https://github-mcp-xxxx-uc.a.run.app/mcp
EMAIL_MCP_URL = os.environ["EMAIL_MCP_URL"]      # e.g. https://email-mcp-xxxx-uc.a.run.app/mcp


def _id_token_for(audience: str) -> str:
    """Cloud Run service-to-service auth: mint an ID token for the target service."""
    auth_req = google.auth.transport.requests.Request()
    return google.oauth2.id_token.fetch_id_token(auth_req, audience)


@asynccontextmanager
async def mcp_session(base_url: str):
    token = _id_token_for(base_url)
    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(base_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


async def call_tool(base_url: str, tool_name: str, arguments: dict) -> dict:
    async with mcp_session(base_url) as session:
        result = await session.call_tool(tool_name, arguments)
        # MCP tool results are a list of content blocks; the servers here return
        # a single JSON text block.
        text = result.content[0].text
        return json.loads(text)
