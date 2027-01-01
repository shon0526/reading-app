import io
import json
import time
import urllib.request
import uuid
from typing import Annotated
from urllib.error import URLError

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jwt import PyJWKClient
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

from app import auth
from app.auth import CurrentUser, get_current_user, get_jwks_client
from app.config import Settings

SUB = str(uuid.uuid4())
EC_KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_EC_KEY = ec.generate_private_key(ec.SECP256R1())
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWKS = {
    "keys": [
        {**ECAlgorithm.to_jwk(EC_KEY.public_key(), as_dict=True), "kid": "ec", "alg": "ES256"},
        {**RSAAlgorithm.to_jwk(RSA_KEY.public_key(), as_dict=True), "kid": "rsa", "alg": "RS256"},
    ]
}
INVALID = "認証情報が無効です"
UNAVAILABLE = "サーバーに接続できません。時間をおいてもう一度お試しください"


def make_token(key=EC_KEY, alg="ES256", kid="ec", **claims):
    now = int(time.time())
    payload = {"sub": SUB, "aud": "authenticated", "exp": now + 3600, "iat": now, **claims}
    payload = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(payload, key, algorithm=alg, headers={"kid": kid} if kid is not None else {})


class Endpoint:
    def __init__(self):
        self.response = JWKS
        self.fetches = 0

    def open(self, request, data=None, timeout=None):
        self.fetches += 1
        if isinstance(self.response, Exception):
            raise self.response
        body = self.response
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        return io.BytesIO(body)


@pytest.fixture
def endpoint(monkeypatch):
    fake = Endpoint()
    monkeypatch.setattr(urllib.request.OpenerDirector, "open",
                        lambda _, *args, **kwargs: fake.open(*args, **kwargs))
    return fake


def client_for(jwks):
    app = FastAPI()

    @app.get("/me")
    def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict[str, str]:
        return {"id": user.id, "access_token": user.access_token}

    app.dependency_overrides[get_jwks_client] = lambda: jwks
    return TestClient(app, raise_server_exceptions=False)


def new_jwks(**kwargs):
    return PyJWKClient("http://127.0.0.1/jwks.json", **kwargs)


@pytest.fixture
def client(endpoint):
    return client_for(new_jwks())


def get_me(client, token):
    return client.get("/me", headers={"Authorization": f"Bearer {token}"})


def assert_401(res, detail=INVALID):
    assert res.status_code == 401
    assert res.json() == {"detail": detail}
    assert res.headers["WWW-Authenticate"] == "Bearer"


def assert_503(res):
    assert res.status_code == 503
    assert res.json() == {"detail": UNAVAILABLE}


@pytest.mark.parametrize("key, alg, kid", [(EC_KEY, "ES256", "ec"), (RSA_KEY, "RS256", "rsa")])
def test_valid_token_returns_user(client, key, alg, kid):
    token = make_token(key, alg, kid)
    res = get_me(client, token)
    assert res.status_code == 200
    assert res.json() == {"id": SUB, "access_token": token}


def test_id_is_normalized_uuid(client):
    res = get_me(client, make_token(sub=SUB.upper()))
    assert res.json()["id"] == SUB


def test_repr_does_not_contain_token():
    assert "secret-token" not in repr(CurrentUser(id=SUB, access_token="secret-token"))


def test_allows_small_clock_skew(client):
    assert get_me(client, make_token(iat=int(time.time()) + 5)).status_code == 200


def test_keys_are_cached(client, endpoint):
    assert get_me(client, make_token()).status_code == 200
    assert get_me(client, make_token()).status_code == 200
    assert endpoint.fetches == 1


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic dXNlcjpwYXNz"}])
def test_missing_bearer_credentials(client, endpoint, headers):
    assert_401(client.get("/me", headers=headers), "認証が必要です")
    assert endpoint.fetches == 0


@pytest.mark.parametrize(
    "token",
    [
        "broken",
        "a.b.c",
        make_token(kid=None),
        make_token(kid=""),
        make_token("k" * 32, "HS256"),
        jwt.encode({"sub": SUB}, None, algorithm="none", headers={"kid": "ec"}),
        jwt.utils.base64url_encode(b"[" * 5000 + b"]" * 5000).decode() + ".e30.x",
    ],
    ids=["broken", "garbage", "no-kid", "empty-kid", "hs256", "none", "deeply-nested"],
)
def test_rejected_without_fetching_keys(client, endpoint, token):
    assert_401(get_me(client, token))
    assert endpoint.fetches == 0


@pytest.mark.parametrize(
    "token",
    [
        make_token(exp=int(time.time()) - 60),
        make_token(exp=None),
        make_token(aud="anon"),
        make_token(aud=None),
        make_token(OTHER_EC_KEY),
        make_token(RSA_KEY, "RS256", "ec"),
        make_token(sub=None),
        make_token(sub="not-a-uuid"),
        make_token(kid="unknown"),
    ],
    ids=["expired", "no-exp", "wrong-aud", "no-aud", "wrong-key", "alg-key-mismatch",
         "no-sub", "sub-not-uuid", "unknown-kid"],
)
def test_invalid_token(client, token):
    assert_401(get_me(client, token))


def test_unknown_kid_after_refetch(endpoint):
    client = client_for(new_jwks(cooldown_duration=0))
    assert_401(get_me(client, make_token(kid="unknown")))
    assert endpoint.fetches == 2


BROKEN_RESPONSES = {
    "connection-error": URLError("refused"),
    "timeout": TimeoutError(),
    "connection-reset": ConnectionResetError(),
    "not-json": b"<html></html>",
    "empty-keys": {"keys": []},
    "array": [],
    "encryption-keys-only": {"keys": [{**JWKS["keys"][0], "use": "enc"}]},
    "unexpected-value-type": {"keys": [{**JWKS["keys"][0], "alg": ["ES256"]}]},
}


@pytest.mark.parametrize("response", BROKEN_RESPONSES.values(), ids=BROKEN_RESPONSES.keys())
def test_jwks_failure_is_503(client, endpoint, response):
    endpoint.response = response
    assert_503(get_me(client, make_token()))


@pytest.mark.parametrize("response", BROKEN_RESPONSES.values(), ids=BROKEN_RESPONSES.keys())
def test_jwks_failure_on_refetch_is_503(endpoint, response):
    client = client_for(new_jwks(cooldown_duration=0))
    assert get_me(client, make_token()).status_code == 200
    endpoint.response = response
    assert_503(get_me(client, make_token(kid="rotated")))


def test_jwks_failure_logs_only_exception_type(client, endpoint, caplog):
    endpoint.response = URLError("internal-detail")
    token = make_token()
    assert_503(get_me(client, token))
    assert [(r.name, r.levelname) for r in caplog.records] == [("app.auth", "WARNING")]
    assert "PyJWKClientConnectionError" in caplog.text
    assert "internal-detail" not in caplog.text
    assert token not in caplog.text


def test_jwks_client_uses_supabase_url(monkeypatch):
    settings = Settings(_env_file=None, supabase_url="https://x.supabase.co/")
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    get_jwks_client.cache_clear()
    try:
        client = get_jwks_client()
        assert client.uri == "https://x.supabase.co/auth/v1/.well-known/jwks.json"
        assert client.timeout == 5
        assert get_jwks_client() is client
    finally:
        get_jwks_client.cache_clear()
