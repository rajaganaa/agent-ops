#!/usr/bin/env python3
"""
CLI trigger for the ops agent.

Usage:
    python run.py --repo owner/name --email recipient@example.com
    python run.py --repo owner/name --email recipient@example.com --endpoint https://coordinator-xxxx-uc.a.run.app

Auth: the coordinator Cloud Run service is deployed with --no-allow-unauthenticated,
so this sends a GCP identity token as a bearer token. Requires `gcloud auth login`
(or GOOGLE_APPLICATION_CREDENTIALS for a service account) to have been run already.
"""
import argparse
import os
import sys
import time

import requests
import google.auth.transport.requests
import google.oauth2.id_token


def get_id_token(audience: str) -> str:
    auth_req = google.auth.transport.requests.Request()
    return google.oauth2.id_token.fetch_id_token(auth_req, audience)


def main():
    parser = argparse.ArgumentParser(description="Trigger the GitHub PR -> email ops agent")
    parser.add_argument("--repo", required=True, help="owner/repo, e.g. octocat/Hello-World")
    parser.add_argument("--email", required=True, help="recipient email address")
    parser.add_argument(
        "--endpoint",
        default=os.environ.get("COORDINATOR_URL"),
        help="Coordinator Cloud Run URL (or set COORDINATOR_URL env var)",
    )
    args = parser.parse_args()

    if not args.endpoint:
        print("error: --endpoint not given and COORDINATOR_URL not set", file=sys.stderr)
        sys.exit(2)

    endpoint = args.endpoint.rstrip("/") + "/run"
    token = get_id_token(args.endpoint)

    start = time.monotonic()
    resp = requests.post(
        endpoint,
        json={"repo_name": args.repo, "recipient_email": args.email},
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )
    elapsed = time.monotonic() - start

    if resp.status_code != 200:
        print(f"FAILED (HTTP {resp.status_code}, {elapsed:.1f}s): {resp.text}", file=sys.stderr)
        sys.exit(1)

    data = resp.json()
    if data.get("status") == "sent":
        print(f"OK: email sent to {args.email} for {args.repo} in {elapsed:.1f}s "
              f"(server-reported {data.get('elapsed_seconds', '?')}s)")
    else:
        print(f"FAILED after {elapsed:.1f}s: {data.get('error', 'unknown error')}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
