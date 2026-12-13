"""Test JWT signing shared by api tests: one RSA key, a verifier that trusts it, headers."""

import time
import uuid
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from f1_api.auth.jwt import JwtVerifier

ISSUER = "http://auth.test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_token(key: rsa.RSAPrivateKey = KEY, **over: object) -> str:
    claims = {
        "sub": "u1",
        "email": "a@b.c",
        "iss": ISSUER,
        "aud": ISSUER,
        "exp": int(time.time()) + 300,
        **over,
    }
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


def public_jwk(key: rsa.RSAPrivateKey = KEY) -> dict[str, Any]:
    jwk: dict[str, Any] = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update({"kid": "k1", "alg": "RS256", "use": "sig"})
    return jwk


def trusting_verifier(key: rsa.RSAPrivateKey = KEY) -> JwtVerifier:
    jwk = public_jwk(key)
    return JwtVerifier(f"{ISSUER}/jwks", ISSUER, jwks_loader=lambda: {"keys": [jwk]})


def headers_for(user_id: str | None = None, **claims: object) -> dict[str, str]:
    sub = user_id or f"user-{uuid.uuid4().hex[:12]}"
    return {"Authorization": f"Bearer {make_token(KEY, sub=sub, email=None, **claims)}"}
