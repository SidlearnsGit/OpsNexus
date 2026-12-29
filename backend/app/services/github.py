"""Read-only GitHub Actions integration and narrowly scoped GitOps rollback dispatch.

Security properties:
- Read-only workflow inspection uses OPSNEXUS_GITHUB_TOKEN (never exposed to frontend).
- GitOps rollback dispatch uses a separate OPSNEXUS_GITHUB_DISPATCH_TOKEN (optional).
- Never simulates successful workflow runs or rollbacks when credentials/network are unavailable.
- Never invokes shell commands.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import httpx

from app.config import Settings

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _compute_duration_seconds(created_at: str | None, updated_at: str | None) -> int | None:
    if not created_at or not updated_at:
        return None
    try:
        start = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        return max(0, int((end - start).total_seconds()))
    except ValueError:
        return None


class GitHubActionsService:
    """Official GitHub REST API wrapper with honest unavailable/rate-limit states."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _headers(self, token: str) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def list_workflow_runs(
        self,
        *,
        page: int = 1,
        per_page: int = 15,
        branch: str | None = None,
    ) -> dict[str, Any]:
        repo = self._settings.github_repo
        if not REPO_RE.match(repo):
            return {
                "source": "unavailable",
                "configured": False,
                "repo": repo,
                "message": "Invalid OPSNEXUS_GITHUB_REPO format (expected owner/repo).",
                "total_count": 0,
                "items": [],
            }

        safe_per_page = max(1, min(per_page, 50))
        safe_page = max(1, page)
        params: dict[str, Any] = {"per_page": safe_per_page, "page": safe_page}
        if branch:
            params["branch"] = branch.strip()

        url = f"{self._settings.github_api_url}/repos/{repo}/actions/runs"
        try:
            with httpx.Client(timeout=self._settings.github_timeout_seconds) as client:
                resp = client.get(
                    url,
                    headers=self._headers(self._settings.github_token),
                    params=params,
                )
        except httpx.HTTPError as exc:
            return {
                "source": "unavailable",
                "configured": bool(self._settings.github_token),
                "repo": repo,
                "message": f"GitHub API unreachable: {exc}",
                "total_count": 0,
                "items": [],
            }

        if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
            reset = resp.headers.get("X-RateLimit-Reset", "")
            return {
                "source": "unavailable",
                "configured": bool(self._settings.github_token),
                "repo": repo,
                "message": f"GitHub API rate limit exceeded (reset epoch: {reset or 'unknown'}).",
                "total_count": 0,
                "items": [],
            }
        if resp.status_code in {401, 403}:
            return {
                "source": "unavailable",
                "configured": bool(self._settings.github_token),
                "repo": repo,
                "message": "GitHub API access denied. Check OPSNEXUS_GITHUB_TOKEN permissions.",
                "total_count": 0,
                "items": [],
            }
        if resp.status_code == 404:
            return {
                "source": "unavailable",
                "configured": bool(self._settings.github_token),
                "repo": repo,
                "message": "Repository not found (set OPSNEXUS_GITHUB_TOKEN for private repos).",
                "total_count": 0,
                "items": [],
            }
        if resp.status_code >= 400:
            return {
                "source": "unavailable",
                "configured": bool(self._settings.github_token),
                "repo": repo,
                "message": f"GitHub API returned HTTP {resp.status_code}.",
                "total_count": 0,
                "items": [],
            }

        payload = resp.json()
        runs = []
        for run in payload.get("workflow_runs", []):
            runs.append(
                {
                    "id": run.get("id"),
                    "name": run.get("name"),
                    "workflow_id": run.get("workflow_id"),
                    "status": run.get("status"),
                    "conclusion": run.get("conclusion"),
                    "head_branch": run.get("head_branch"),
                    "head_sha": run.get("head_sha", ""),
                    "short_sha": str(run.get("head_sha", ""))[:7],
                    "run_number": run.get("run_number"),
                    "event": run.get("event"),
                    "html_url": run.get("html_url"),
                    "actor": (run.get("actor") or {}).get("login"),
                    "created_at": run.get("created_at"),
                    "updated_at": run.get("updated_at"),
                    "duration_seconds": _compute_duration_seconds(
                        run.get("run_started_at") or run.get("created_at"),
                        run.get("updated_at"),
                    ),
                }
            )

        return {
            "source": "github_live",
            "configured": bool(self._settings.github_token),
            "repo": repo,
            "page": safe_page,
            "per_page": safe_per_page,
            "total_count": int(payload.get("total_count", len(runs))),
            "message": "Live data from GitHub Actions API.",
            "items": runs,
        }

    def dispatch_rollback_workflow(
        self,
        *,
        rollback_id: int,
        application_name: str,
        environment: str,
        target_image_ref: str,
        target_version: str,
        target_digest: str,
        idempotency_key: str,
        ref: str = "master",
    ) -> dict[str, Any]:
        """Trigger the controlled GitOps rollback workflow via GitHub Actions dispatch.

        Returns execution_status: 'dispatched' | 'unconfigured' | 'failed'.
        Never claims success when the dispatch token is missing or the API rejects the request.
        """
        token = self._settings.github_dispatch_token
        if not token:
            return {
                "execution_status": "unconfigured",
                "external_run_url": "",
                "error": (
                    "OPSNEXUS_GITHUB_DISPATCH_TOKEN not configured. "
                    "Rollback approved in audit log; execute manually via Git revert or "
                    f"workflow '{self._settings.github_rollback_workflow}'."
                ),
            }

        repo = self._settings.github_repo
        if not REPO_RE.match(repo):
            return {
                "execution_status": "failed",
                "external_run_url": "",
                "error": "Invalid OPSNEXUS_GITHUB_REPO format.",
            }

        url = (
            f"{self._settings.github_api_url}/repos/{repo}/actions/workflows/"
            f"{self._settings.github_rollback_workflow}/dispatches"
        )
        body = {
            "ref": ref,
            "inputs": {
                "rollback_id": str(rollback_id),
                "application": application_name,
                "environment": environment,
                "target_image_ref": target_image_ref,
                "target_version": target_version,
                "target_digest": target_digest,
                "idempotency_key": idempotency_key,
            },
        }
        try:
            with httpx.Client(timeout=self._settings.github_timeout_seconds) as client:
                resp = client.post(url, headers=self._headers(token), json=body)
        except httpx.HTTPError as exc:
            return {
                "execution_status": "failed",
                "external_run_url": "",
                "error": f"Failed to dispatch GitOps rollback workflow: {exc}",
            }

        if resp.status_code == 204:
            return {
                "execution_status": "dispatched",
                "external_run_url": f"https://github.com/{repo}/actions/workflows/{self._settings.github_rollback_workflow}",
                "error": "",
            }

        return {
            "execution_status": "failed",
            "external_run_url": "",
            "error": f"GitHub dispatch API returned HTTP {resp.status_code}.",
        }
