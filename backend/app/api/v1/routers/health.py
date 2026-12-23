from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", status_code=status.HTTP_200_OK)
async def liveness():
    """Process is up. Kubernetes uses this to decide whether to restart the pod."""
    return {"status": "alive"}


@router.get("/ready", status_code=status.HTTP_200_OK)
async def readiness(db: AsyncSession = Depends(get_db)):
    """Dependencies (DB) are reachable. Kubernetes uses this to gate traffic."""
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}
