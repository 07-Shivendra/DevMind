"""Creates a system-level API key that can act across every organization
(used by the scheduler's multi-org sync — see app/api/v1/routers/admin.py).

Deliberately NOT an HTTP endpoint: if minting a cross-tenant credential were
reachable over the API, any bug in the owner/admin role check would be a
tenant-isolation break, not just an inconvenience. Requiring direct
database/cluster access to run this script means creating a system key
requires the same access level as, say, connecting to Postgres directly —
consistent with how much trust a cross-org credential deserves.

Usage (from backend/, with DATABASE_URL set / .env present):
    python ../scripts/create_system_api_key.py "scheduler-prod"
"""
import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.core.security import generate_api_key, hash_api_key  # noqa: E402
from app.db.session import AsyncSessionLocal  # noqa: E402
from app.models.user import APIKey  # noqa: E402


async def main(name: str) -> None:
    raw_key = generate_api_key()

    async with AsyncSessionLocal() as db:
        api_key = APIKey(
            id=uuid.uuid4(),
            organization_id=None,
            name=name,
            key_hash=hash_api_key(raw_key),
            is_system=True,
        )
        db.add(api_key)
        await db.commit()

    print(f"System API key created: {name}")
    print(f"Key (shown once, store it now): {raw_key}")
    print("Use as SCHEDULER_API_KEY / X-API-Key header for cross-org scheduler calls.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python create_system_api_key.py <key-name>")
        sys.exit(1)
    asyncio.run(main(sys.argv[1]))
