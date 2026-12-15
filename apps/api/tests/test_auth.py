import time

import jwt
import pytest
from auth_fixtures import ISSUER, public_jwk
from auth_fixtures import make_token as _token
from cryptography.hazmat.primitives.asymmetric import rsa
from f1_api.auth.jwt import JwtVerifier, Principal, current_principal, reauth_principal
from f1_api.errors import ProblemError, install_error_handlers
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _app(key: rsa.RSAPrivateKey) -> FastAPI:
    jwk = public_jwk(key)
    verifier = JwtVerifier("http://auth.test/jwks", ISSUER, jwks_loader=lambda: {"keys": [jwk]})
    app = FastAPI()
    app.state.verifier = verifier
    install_error_handlers(app)

    @app.get("/me")
    async def me(p: Principal = Depends(current_principal)) -> dict[str, str | None]:  # noqa: B008
        return {"user_id": p.user_id, "email": p.email}

    return app


async def _get(key: rsa.RSAPrivateKey, header: str | None) -> int:
    async with AsyncClient(transport=ASGITransport(app=_app(key)), base_url="http://t") as c:
        r = await c.get("/me", headers={"Authorization": header} if header else {})
        return r.status_code


async def test_valid_token_ok(key: rsa.RSAPrivateKey) -> None:
    assert await _get(key, f"Bearer {_token(key)}") == 200


async def test_better_auth_audience_is_accepted_and_others_rejected(key: rsa.RSAPrivateKey) -> None:
    # Better Auth's jwt plugin sets aud to its base URL, which is also the issuer.
    assert await _get(key, f"Bearer {_token(key, aud=ISSUER)}") == 200
    assert await _get(key, f"Bearer {_token(key, aud='http://other-app')}") == 401


async def test_missing_header_401(key: rsa.RSAPrivateKey) -> None:
    assert await _get(key, None) == 401


async def test_expired_401(key: rsa.RSAPrivateKey) -> None:
    assert await _get(key, f"Bearer {_token(key, exp=int(time.time()) - 10)}") == 401


async def test_wrong_issuer_401(key: rsa.RSAPrivateKey) -> None:
    assert await _get(key, f"Bearer {_token(key, iss='http://evil')}") == 401


async def test_garbage_token_401(key: rsa.RSAPrivateKey) -> None:
    assert await _get(key, "Bearer not-a-jwt") == 401


async def test_signed_with_other_key_401(key: rsa.RSAPrivateKey) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert await _get(key, f"Bearer {_token(other)}") == 401


def test_unknown_kid_refetch_is_rate_limited(key: rsa.RSAPrivateKey) -> None:
    jwk = public_jwk(key)
    calls = 0
    now = [1000.0]

    def loader() -> dict[str, object]:
        nonlocal calls
        calls += 1
        return {"keys": [jwk]}

    verifier = JwtVerifier(
        "http://auth.test/jwks", ISSUER, jwks_loader=loader, clock=lambda: now[0]
    )
    forged = jwt.encode(
        {"sub": "u", "iss": ISSUER, "exp": int(time.time()) + 60},
        key,
        algorithm="RS256",
        headers={"kid": "unknown"},
    )
    for _ in range(50):
        with pytest.raises(ProblemError):
            verifier.verify(forged)
    assert calls == 1  # initial load only; forced refresh suppressed within interval

    now[0] += 31
    with pytest.raises(ProblemError):
        verifier.verify(forged)
    assert calls == 2  # one forced refresh allowed after the interval

    assert verifier.verify(_token(key)).user_id == "u1"  # known kid still verifies


@pytest.mark.parametrize(
    ("claims", "status"),
    [
        ({"reauth": "account-delete"}, 200),
        ({}, 403),  # an ordinary session token
        ({"reauth": "account-delete", "exp": int(time.time()) - 5}, 403),  # expired
        ({"reauth": "password-change"}, 403),  # minted for something else
    ],
)
async def test_reauth_principal_needs_an_unexpired_token_for_its_purpose(
    key: rsa.RSAPrivateKey, claims: dict[str, object], status: int
) -> None:
    app = _app(key)

    @app.delete("/danger")
    async def danger(
        p: Principal = Depends(reauth_principal("account-delete")),  # noqa: B008
    ) -> dict[str, str]:
        return {"user_id": p.user_id}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.delete("/danger", headers={"Authorization": f"Bearer {_token(key, **claims)}"})
        assert (
            await c.get("/me", headers={"Authorization": f"Bearer {_token(key, **claims)}"})
        ).status_code == (401 if "exp" in claims else 200)
    assert r.status_code == status
    if status == 403:
        assert r.json()["code"] == "REAUTH_REQUIRED"
