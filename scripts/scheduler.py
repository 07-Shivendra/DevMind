"""Background scheduler for non-k8s deployments (docker-compose, a single
VM). Kubernetes deployments should use the CronJobs in
infra/helm/devmind/templates/cronjobs.yaml instead — this script exists so
docker-compose users get the same "sync happens on a schedule, not just on
button click" behavior without needing a k8s cluster.

Usage: run as its own container/process (see the `scheduler` service added
to docker-compose.yml) with DEVMIND_API_URL and DEVMIND_API_KEY set.

Requires: pip install apscheduler httpx
"""
import asyncio
import os

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler

API_URL = os.environ.get("DEVMIND_API_URL", "http://backend:8000")
API_KEY = os.environ.get("DEVMIND_API_KEY", "")

SYNC_INTERVAL_MINUTES = int(os.environ.get("SYNC_INTERVAL_MINUTES", "360"))  # 6 hours
METRICS_INTERVAL_MINUTES = int(os.environ.get("METRICS_INTERVAL_MINUTES", "15"))


async def _call(path: str) -> None:
    if not API_KEY:
        print(f"[scheduler] DEVMIND_API_KEY not set, skipping {path}")
        return
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(f"{API_URL}{path}", headers={"X-API-Key": API_KEY})
            response.raise_for_status()
            print(f"[scheduler] {path} -> {response.status_code}: {response.json()}")
    except httpx.HTTPError as exc:
        print(f"[scheduler] {path} failed: {exc}")


async def sync_repositories() -> None:
    await _call("/api/v1/admin/sync-all-repositories")


async def pull_metrics() -> None:
    await _call("/api/v1/admin/pull-all-metrics")


async def main() -> None:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(sync_repositories, "interval", minutes=SYNC_INTERVAL_MINUTES, next_run_time=None)
    scheduler.add_job(pull_metrics, "interval", minutes=METRICS_INTERVAL_MINUTES, next_run_time=None)
    scheduler.start()
    print(
        f"[scheduler] started — sync every {SYNC_INTERVAL_MINUTES}m, "
        f"metrics every {METRICS_INTERVAL_MINUTES}m, target {API_URL}"
    )
    # Keep the process alive; APScheduler's asyncio scheduler runs on the
    # running event loop rather than blocking, so we need something here to
    # actually keep that loop alive.
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
