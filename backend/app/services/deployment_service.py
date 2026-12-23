import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.deployment import Deployment
from app.models.repository import Repository
from app.services.github_service import GitHubService
from app.services.graph_service import GraphService
from app.services.slack_service import SlackNotifier

logger = get_logger(__name__)
_slack = SlackNotifier()

# Workflow names commonly used for deploy jobs (vs. CI/lint/test jobs we
# don't want counted as "deployments"). This is a heuristic, not a config
# option, on purpose for the MVP: asking users to map their own workflow
# names to "is this a deploy" adds setup friction before the feature has
# proven useful. Revisit as a per-repo setting if the heuristic misses too
# often in practice — see ROADMAP.md.
_DEPLOY_WORKFLOW_HINTS = ("deploy", "release", "publish", "cd")


def _looks_like_deployment(workflow_name: str) -> bool:
    lowered = workflow_name.lower()
    return any(hint in lowered for hint in _DEPLOY_WORKFLOW_HINTS)


class DeploymentIngestionService:
    """CI/CD Integration module: turns GitHub Actions workflow runs into
    Deployment history, both in Postgres (for the dashboard) and the graph
    (so `deployments_for_commit` can answer "which deployment introduced
    this" once an Incident Agent or a human asks).
    """

    def __init__(self, db: AsyncSession, github: GitHubService, graph: GraphService | None = None):
        self._db = db
        self._github = github
        self._graph = graph

    async def sync_deployments(self, repository: Repository) -> int:
        runs = await self._github.fetch_workflow_runs(repository.github_owner, repository.github_name)

        deployments: list[Deployment] = []
        for run in runs:
            name = run.get("name", "")
            if not _looks_like_deployment(name):
                continue

            conclusion = run.get("conclusion", "success")
            status = "success" if conclusion == "success" else "failed"

            deployment = Deployment(
                id=uuid.uuid4(),
                repository_id=repository.id,
                commit_sha=run.get("head_sha", ""),
                environment="production",  # GitHub Actions doesn't expose environment on the run itself
                status=status,
                workflow_run_id=str(run.get("id", "")),
                deployed_at=run.get("updated_at", run.get("created_at", "")),
            )
            deployments.append(deployment)

        self._db.add_all(deployments)
        await self._db.flush()

        if self._graph:
            for d in deployments:
                await self._graph.upsert_deployment(
                    deployment_id=str(d.id),
                    repository_id=str(repository.id),
                    commit_sha=d.commit_sha,
                    status=d.status,
                    environment=d.environment,
                    deployed_at=d.deployed_at,
                )

        for d in deployments:
            if d.status != "success":
                await _slack.send(
                    f":x: Deployment failed: *{repository.full_name}* "
                    f"commit `{d.commit_sha[:8]}` ({d.environment})"
                )

        logger.info("deployments_synced", repository=repository.full_name, count=len(deployments))
        return len(deployments)
