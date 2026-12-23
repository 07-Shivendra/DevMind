from app.models.repository import Repository
from app.repositories.base import OrgScopedRepository


class RepositoryRepository(OrgScopedRepository[Repository]):
    model = Repository
