#!/usr/bin/env python3
"""
Eval harness per the deliverable spec: run against 3 real repos and verify:
  1. PR count/titles/links match GitHub's own API (ground truth) - no hallucinations, none dropped.
  2. End-to-end latency < 60s.
  3. Coordinator returns status "sent".

This does NOT verify the email actually arrived in the inbox (that requires IMAP/Gmail
read access, which is intentionally out of scope for a send-only credential setup) -
it verifies the coordinator's own report plus that the underlying data it sent was
correct, by independently querying the GitHub API and diffing against what the
coordinator's GitHub Agent step would have produced.

Usage:
    GITHUB_TOKEN=... python eval.py --endpoint https://coordinator-xxx.run.app \
        --repo octocat/Hello-World --repo pallets/flask --repo psf/requests \
        --email you@example.com
"""
import argparse
import os
import sys
import time

import requests
import google.auth.transport.requests
import google.oauth2.id_token

GITHUB_API = "https://api.github.com"


def get_id_token(audience: str) -> str:
    auth_req = google.auth.transport.requests.Request()
    return google.oauth2.id_token.fetch_id_token(auth_req, audience)


def ground_truth_prs(repo: str, github_token: str) -> list[dict]:
    owner, name = repo.split("/", 1)
    resp = requests.get(
        f"{GITHUB_API}/repos/{owner}/{name}/pulls",
        params={"state": "open", "per_page": 100},
        headers={"Authorization": f"Bearer {github_token}",
                 "Accept": "application/vnd.github+json"},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def run_case(endpoint: str, repo: str, email: str, github_token: str) -> dict:
    truth = ground_truth_prs(repo, github_token)
    truth_titles = {pr["title"] for pr in truth}
    truth_urls = {pr["html_url"] for pr in truth}

    token = get_id_token(endpoint)
    start = time.monotonic()
    resp = requests.post(
        endpoint.rstrip("/") + "/run",
        params={"debug": "true"},
        json={"repo_name": repo, "recipient_email": email},
        headers={"Authorization": f"Bearer {token}"},
        timeout=65,
    )
    elapsed = time.monotonic() - start

    result = {
        "repo": repo,
        "http_status": resp.status_code,
        "elapsed_seconds": round(elapsed, 2),
        "latency_ok": elapsed < 60,
        "ground_truth_pr_count": len(truth),
    }

    if resp.status_code == 200:
        body = resp.json()
        result["agent_status"] = body.get("status")
        result["sent_ok"] = body.get("status") == "sent"

        agent_summary = body.get("summary") or []
        agent_titles = {pr["title"] for pr in agent_summary}
        agent_urls = {pr["url"] for pr in agent_summary}

        result["count_matches"] = len(agent_summary) == len(truth)
        result["missing_prs"] = sorted(truth_titles - agent_titles)       # dropped
        result["hallucinated_prs"] = sorted(agent_titles - truth_titles)  # invented
        result["url_mismatches"] = sorted(agent_urls - truth_urls)
        result["accurate"] = (
            not result["missing_prs"]
            and not result["hallucinated_prs"]
            and not result["url_mismatches"]
        )
    else:
        result["agent_status"] = "http_error"
        result["sent_ok"] = False
        result["accurate"] = False

    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--repo", action="append", required=True,
                         help="owner/repo, repeat for multiple repos")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()

    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        print("error: set GITHUB_TOKEN (read-only PAT) for ground-truth queries", file=sys.stderr)
        sys.exit(2)

    all_ok = True
    for repo in args.repo:
        r = run_case(args.endpoint, repo, args.email, github_token)
        ok = r["latency_ok"] and r["sent_ok"] and r.get("accurate", False)
        all_ok = all_ok and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {repo}: "
              f"{r['elapsed_seconds']}s, status={r['agent_status']}, "
              f"open_prs(ground_truth)={r['ground_truth_pr_count']}, "
              f"missing={r.get('missing_prs')}, hallucinated={r.get('hallucinated_prs')}")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
