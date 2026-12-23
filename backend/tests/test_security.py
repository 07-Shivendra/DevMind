from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("correct-horse-battery-staple")
    assert verify_password("correct-horse-battery-staple", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_roundtrip():
    token = create_access_token(subject="user-123", org_id="org-456")
    claims = decode_token(token)
    assert claims is not None
    assert claims["sub"] == "user-123"
    assert claims["type"] == "access"
    assert claims["org_id"] == "org-456"


def test_refresh_token_type_distinguishes_from_access():
    refresh = create_refresh_token(subject="user-123")
    claims = decode_token(refresh)
    assert claims["type"] == "refresh"


def test_decode_rejects_garbage_token():
    assert decode_token("not-a-real-token") is None
