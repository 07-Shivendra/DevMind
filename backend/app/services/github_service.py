from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class GitHubRateLimitError(Exception):
    pass


class GitHubService:
    """Thin, resilient wrapper around the GitHub REST API.

    Why REST over GraphQL: simpler pagination model for commits/PRs at this
    stage; GraphQL is worth revisiting once we need fewer round trips for
    deeply nested data (reviews + review comments + linked issues in one call).
    """

    def __init__(self, token: str | None = None, base_url: str | None = None):
        self._token = token or settings.github_token
        self._base_url = base_url or settings.github_api_url

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    @retry(
        retry=retry_if_exception_type(GitHubRateLimitError),
        wait=wait_exponential(multiplier=2, min=2, max=60),
        stop=stop_after_attempt(5),
    )
    async def _get(self, client: httpx.AsyncClient, path: str, params: dict[str, Any] | None = None) -> Any:
        response = await client.get(path, headers=self._headers(), params=params)
        if response.status_code == 403 and response.headers.get("X-RateLimit-Remaining") == "0":
            logger.warning("github_rate_limited", path=path)
            raise GitHubRateLimitError(path)
        response.raise_for_status()
        return response.json()

    async def fetch_commits(self, owner: str, repo: str, branch: str = "main", per_page: int = 100, max_pages: int = 5) -> list[dict]:
        commits: list[dict] = []
        async with httpx.AsyncClient(base_url=self._base_url, timeout=30) as client:
            for page in range(1, max_pages + 1):
                batch = await self._get(
                    client,
                    f"/repos/{owner}/{repo}/commits",
                    params={"sha": branch, "per_page": per_page, "page": page},
                )
                if not batch:
                    break
                commits.extend(batch)
                if len(batch) < per_page:
                    break
        logger.info("github_commits_fetched", owner=owner, repo=repo, count=len(commits))
        return commits

    async def fetch_pull_requests(self, owner: str, repo: str, state: str = "all", per_page: int = 100, max_pages: int = 5) -> list[dict]:
        prs: list[dict] = []
        async with httpx.AsyncClient(base_url=self._base_url, timeout=30) as client:
            for page in range(1, max_pages + 1):
                batch = await self._get(
                    client,
                    f"/repos/{owner}/{repo}/pulls",
                    params={"state": state, "per_page": per_page, "page": page},
                )
                if not batch:
                    break
                prs.extend(batch)
                if len(batch) < per_page:
                    break
        logger.info("github_prs_fetched", owner=owner, repo=repo, count=len(prs))
        return prs

    async def fetch_commit_detail(self, owner: str, repo: str, sha: str) -> dict:
        async with httpx.AsyncClient(base_url=self._base_url, timeout=30) as client:
            return await self._get(client, f"/repos/{owner}/{repo}/commits/{sha}")

    async def fetch_workflow_runs(self, owner: str, repo: str, per_page: int = 50, max_pages: int = 3) -> list[dict]:
        """CI/CD deployment history — Module: CI/CD Integration. Each
        completed workflow run on the default branch is treated as a
        deployment candidate; `DeploymentIngestionService` filters to the
        ones that look like actual deploy jobs (see its docstring for why
        that filter is heuristic rather than exact).
        """
        runs: list[dict] = []
        async with httpx.AsyncClient(base_url=self._base_url, timeout=30) as client:
            for page in range(1, max_pages + 1):
                response = await self._get(
                    client,
                    f"/repos/{owner}/{repo}/actions/runs",
                    params={"per_page": per_page, "page": page, "status": "completed"},
                )
                batch = response.get("workflow_runs", [])
                if not batch:
                    break
                runs.extend(batch)
                if len(batch) < per_page:
                    break
        logger.info("github_workflow_runs_fetched", owner=owner, repo=repo, count=len(runs))
        return runs
