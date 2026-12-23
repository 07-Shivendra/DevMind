import os
from abc import ABC, abstractmethod
from functools import lru_cache

from app.core.logging import get_logger

logger = get_logger(__name__)


class SecretsProvider(ABC):
    @abstractmethod
    def get(self, key: str, default: str = "") -> str:
        ...


class EnvSecretsProvider(SecretsProvider):
    """Default provider: reads from environment variables / `.env` (via
    pydantic-settings, which is what `core/config.py` actually uses day to
    day). This class exists mainly so the other providers below have a
    documented fallback and a consistent interface — most of this app reads
    config through `Settings` directly, not through this abstraction.
    """

    def get(self, key: str, default: str = "") -> str:
        return os.environ.get(key, default)


class AWSSecretsManagerProvider(SecretsProvider):
    """Fetches secrets from AWS Secrets Manager at startup and caches them
    in memory for the process lifetime — not fetched per-request, since
    Secrets Manager has both cost and latency per call. Requires `boto3`
    (optional dependency, see requirements-secrets.txt) and IAM permissions
    for `secretsmanager:GetSecretValue` on the given secret ARN/name.

    Secret is expected to be a single JSON object: {"SECRET_KEY": "...",
    "DATABASE_URL": "...", ...} — one Secrets Manager secret holding all of
    DevMind's config, not one secret per key (fewer API calls, and it's how
    the AWS console's "secret" concept is commonly used for app config).
    """

    def __init__(self, secret_name: str, region: str):
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "AWSSecretsManagerProvider requires boto3 — pip install -r requirements-secrets.txt"
            ) from exc

        import json

        client = boto3.client("secretsmanager", region_name=region)
        response = client.get_secret_value(SecretId=secret_name)
        self._secrets: dict[str, str] = json.loads(response["SecretString"])
        logger.info("secrets_loaded_from_aws", secret_name=secret_name, key_count=len(self._secrets))

    def get(self, key: str, default: str = "") -> str:
        return self._secrets.get(key, default)


class VaultSecretsProvider(SecretsProvider):
    """Fetches secrets from HashiCorp Vault's KV v2 engine at startup,
    cached for the process lifetime (same reasoning as the AWS provider —
    no per-request Vault calls). Requires `hvac` (optional dependency, see
    requirements-secrets.txt) and a Vault token with read access to the
    given path, typically injected via a Kubernetes auth method + the Vault
    Agent sidecar rather than a static token in production.
    """

    def __init__(self, vault_addr: str, vault_token: str, secret_path: str):
        try:
            import hvac
        except ImportError as exc:
            raise RuntimeError("VaultSecretsProvider requires hvac — pip install -r requirements-secrets.txt") from exc

        client = hvac.Client(url=vault_addr, token=vault_token)
        if not client.is_authenticated():
            raise RuntimeError("Vault authentication failed — check VAULT_TOKEN")

        response = client.secrets.kv.v2.read_secret_version(path=secret_path)
        self._secrets: dict[str, str] = response["data"]["data"]
        logger.info("secrets_loaded_from_vault", path=secret_path, key_count=len(self._secrets))

    def get(self, key: str, default: str = "") -> str:
        return self._secrets.get(key, default)


@lru_cache
def get_secrets_provider() -> SecretsProvider:
    """Resolved once per process from `SECRETS_PROVIDER` env var — read
    directly via `os.environ` here rather than through `Settings`, since
    `Settings` itself may need secrets this provider supplies (chicken/egg:
    the provider can't depend on the settings object it's used to fill in).

    `SECRETS_PROVIDER=env` (default): use environment variables / `.env`
    directly — this is what docker-compose and most first deployments use.
    `SECRETS_PROVIDER=aws`: requires AWS_SECRET_NAME, AWS_REGION.
    `SECRETS_PROVIDER=vault`: requires VAULT_ADDR, VAULT_TOKEN, VAULT_SECRET_PATH.
    """
    provider = os.environ.get("SECRETS_PROVIDER", "env")

    if provider == "aws":
        return AWSSecretsManagerProvider(
            secret_name=os.environ["AWS_SECRET_NAME"], region=os.environ.get("AWS_REGION", "us-east-1")
        )
    if provider == "vault":
        return VaultSecretsProvider(
            vault_addr=os.environ["VAULT_ADDR"],
            vault_token=os.environ["VAULT_TOKEN"],
            secret_path=os.environ.get("VAULT_SECRET_PATH", "devmind/config"),
        )
    return EnvSecretsProvider()
