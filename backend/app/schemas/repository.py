import uuid

from pydantic import BaseModel


class ConnectRepositoryRequest(BaseModel):
    github_owner: str
    github_name: str
    default_branch: str = "main"


class RepositoryResponse(BaseModel):
    id: uuid.UUID
    github_owner: str
    github_name: str
    default_branch: str
    is_syncing: bool
    last_synced_at: str | None

    model_config = {"from_attributes": True}


class SyncResultResponse(BaseModel):
    commits_ingested: int
    pull_requests_ingested: int
    deployments_ingested: int
