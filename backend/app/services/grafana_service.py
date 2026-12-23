import uuid

import httpx
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.grafana_dashboard import GrafanaDashboard

logger = get_logger(__name__)


class GrafanaService:
    """Module: Grafana dashboard metadata ingestion — the last piece of
    Module 4's original "OpenTelemetry / Prometheus / Grafana" scope.
    Pulls dashboard search results (title, url, folder, tags) via
    Grafana's `/api/search` endpoint. Requires a Grafana API token (Viewer
    role is sufficient — this never queries panel data, only metadata).
    """

    def __init__(self, db: AsyncSession, grafana_url: str, api_token: str):
        self._db = db
        self._grafana_url = grafana_url.rstrip("/")
        self._api_token = api_token

    async def pull_dashboards(self, organization_id: uuid.UUID) -> dict[str, int]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self._grafana_url}/api/search",
                params={"type": "dash-db"},
                headers={"Authorization": f"Bearer {self._api_token}"},
            )
            response.raise_for_status()
            results = response.json()

        # Replace-all-on-pull for this org: dashboards get renamed/deleted
        # in Grafana and there's no cheap way to detect that from a search
        # result diff, so a full refresh each pull is simpler and correct.
        await self._db.execute(delete(GrafanaDashboard).where(GrafanaDashboard.organization_id == organization_id))

        dashboards = [
            GrafanaDashboard(
                id=uuid.uuid4(),
                organization_id=organization_id,
                uid=item.get("uid", ""),
                title=item.get("title", "Untitled"),
                url=f"{self._grafana_url}{item.get('url', '')}",
                folder_title=item.get("folderTitle"),
                tags=item.get("tags", []),
            )
            for item in results
        ]
        self._db.add_all(dashboards)
        await self._db.flush()

        logger.info("grafana_dashboards_ingested", count=len(dashboards))
        return {"dashboards_ingested": len(dashboards)}
