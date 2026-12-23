from app.core.secrets import EnvSecretsProvider
from app.core.security import generate_api_key, hash_api_key


def test_generate_api_key_has_expected_prefix():
    key = generate_api_key()
    assert key.startswith("dvmd_")
    assert len(key) > 20


def test_generate_api_key_is_unique():
    assert generate_api_key() != generate_api_key()


def test_hash_api_key_is_deterministic():
    key = "dvmd_test123"
    assert hash_api_key(key) == hash_api_key(key)


def test_hash_api_key_differs_for_different_keys():
    assert hash_api_key("dvmd_a") != hash_api_key("dvmd_b")


def test_env_secrets_provider_reads_environment(monkeypatch):
    monkeypatch.setenv("TEST_SECRET_KEY", "test-value")
    provider = EnvSecretsProvider()
    assert provider.get("TEST_SECRET_KEY") == "test-value"


def test_env_secrets_provider_returns_default_when_missing():
    provider = EnvSecretsProvider()
    assert provider.get("DOES_NOT_EXIST_KEY", "fallback") == "fallback"
