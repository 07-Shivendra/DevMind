import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.security import generate_api_key, hash_api_key
from app.db.session import get_db
from app.models.user import APIKey, User
from app.schemas.auth import ApiKeySchema, CreateApiKeyRequest, CreateApiKeyResponse

router = APIRouter(prefix="/api-keys", tags=["api-keys"])

# API keys are meant for service-to-service calls (the scheduler, webhook
# receivers forwarding into DevMind, CI jobs) — not for a human's browser
# session, which uses JWT. Restricting creation to owner/admin keeps
# "who can mint a long-lived credential" narrower than "who can log in."
_KEY_MANAGEMENT_ROLES = {"owner", "admin"}


def _require_key_management_role(user: User) -> None:
    if user.role not in _KEY_MANAGEMENT_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owners/admins can manage API keys")


@router.post("", response_model=CreateApiKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: CreateApiKeyRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    _require_key_management_role(user)

    raw_key = generate_api_key()
    api_key = APIKey(
        id=uuid.uuid4(),
        organization_id=user.organization_id,
        name=payload.name,
        key_hash=hash_api_key(raw_key),
    )
    db.add(api_key)
    await db.commit()

    return CreateApiKeyResponse(id=api_key.id, name=api_key.name, api_key=raw_key)


@router.get("", response_model=list[ApiKeySchema])
async def list_api_keys(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = await db.scalars(select(APIKey).where(APIKey.organization_id == user.organization_id))
    return list(rows.all())


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(key_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _require_key_management_role(user)

    key = await db.get(APIKey, key_id)
    if not key or key.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")

    key.is_active = False
    await db.commit()
