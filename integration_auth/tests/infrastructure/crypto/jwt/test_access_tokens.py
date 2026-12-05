"""Exercise actual RSA signatures and negative JWT cases, not mocked crypto."""

from dataclasses import replace
from time import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, generate_private_key

from integration_auth.application.dto.tokens import MachineAccessTokenClaims
from integration_auth.application.errors.tokens import InvalidMachineAccessTokenError
from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationCredentialId,
    IntegrationScope,
    Permission,
)
from integration_auth.infrastructure.crypto.jwt import (
    JwtAccessTokenSigner,
    JwtAccessTokenVerifier,
    JwtClaimsMapper,
)


@pytest.fixture(scope="module")
def key() -> RSAPrivateKey:
    return generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def claims() -> MachineAccessTokenClaims:
    now = int(time())
    return MachineAccessTokenClaims(
        issuer="https://issuer.example",
        audience="https://service.example/mcp",
        client_id=IntegrationClientId("client-1"),
        credential_id=IntegrationCredentialId("credential-1"),
        token_id="token-1",
        issued_at=now,
        expires_at=now + 120,
        permissions=frozenset({Permission("catalog.read"), Permission("catalog.write")}),
        scopes=frozenset({IntegrationScope("store", "s1")}),
    )


@pytest.fixture
def verifier(key: RSAPrivateKey, claims: MachineAccessTokenClaims) -> JwtAccessTokenVerifier:
    return JwtAccessTokenVerifier(
        public_keys={"key-1": key.public_key()},
        issuer=claims.issuer,
        audience=claims.audience,
        mapper=JwtClaimsMapper(),
    )


def test_round_trip(
    key: RSAPrivateKey, claims: MachineAccessTokenClaims, verifier: JwtAccessTokenVerifier
) -> None:
    signer = JwtAccessTokenSigner(private_key=key, key_id="key-1", mapper=JwtClaimsMapper())
    token = signer.sign(claims)
    assert verifier.verify(token) == claims
    assert jwt.get_unverified_header(token)["typ"] == "at+jwt"
    assert jwt.get_unverified_header(token)["alg"] == "RS256"


@pytest.mark.parametrize(
    "name,value",
    [
        ("iss", "https://other.example"),
        ("aud", "https://other.example/mcp"),
        ("aud", ["https://service.example/mcp", "https://other.example/mcp"]),
        ("sub", "other-client"),
        ("client_id", ""),
        ("integration_credential_id", "invalid id"),
        ("jti", ""),
        ("iat", True),
        ("exp", "9999999999"),
        ("scope", "catalog.read *"),
        ("scope", ["catalog.read"]),
        ("integration_resource_scopes", "store:s1"),
        ("integration_resource_scopes", [42]),
        ("integration_resource_scopes", ["store:*"]),
    ],
)
def test_rejects_invalid_claims(
    key: RSAPrivateKey,
    claims: MachineAccessTokenClaims,
    verifier: JwtAccessTokenVerifier,
    name: str,
    value: object,
) -> None:
    payload = JwtClaimsMapper().to_payload(claims)
    payload[name] = value
    token = jwt.encode(payload, key, algorithm="RS256", headers={"typ": "at+jwt", "kid": "key-1"})
    with pytest.raises(InvalidMachineAccessTokenError, match="Invalid machine access token"):
        verifier.verify(token)


@pytest.mark.parametrize("name", ["jti", "scope", "integration_credential_id", "exp"])
def test_rejects_missing_claim(
    key: RSAPrivateKey,
    claims: MachineAccessTokenClaims,
    verifier: JwtAccessTokenVerifier,
    name: str,
) -> None:
    payload = JwtClaimsMapper().to_payload(claims)
    del payload[name]
    token = jwt.encode(payload, key, algorithm="RS256", headers={"typ": "at+jwt", "kid": "key-1"})
    with pytest.raises(InvalidMachineAccessTokenError):
        verifier.verify(token)


@pytest.mark.parametrize(
    "headers",
    [
        {"typ": "JWT", "kid": "key-1"},
        {"typ": "at+jwt", "kid": "unknown"},
        {"typ": "at+jwt"},
        {"typ": "at+jwt", "kid": "key-1", "crit": ["unrecognized"]},
    ],
)
def test_rejects_invalid_headers(
    key: RSAPrivateKey,
    claims: MachineAccessTokenClaims,
    verifier: JwtAccessTokenVerifier,
    headers: dict[str, object],
) -> None:
    token = jwt.encode(
        JwtClaimsMapper().to_payload(claims), key, algorithm="RS256", headers=headers
    )
    with pytest.raises(InvalidMachineAccessTokenError):
        verifier.verify(token)


def test_rejects_other_signature_and_algorithm(
    claims: MachineAccessTokenClaims, verifier: JwtAccessTokenVerifier
) -> None:
    other_key = generate_private_key(public_exponent=65537, key_size=2048)
    payload = JwtClaimsMapper().to_payload(claims)
    headers = {"typ": "at+jwt", "kid": "key-1"}
    wrong_key = jwt.encode(payload, other_key, algorithm="RS256", headers=headers)
    wrong_algorithm = jwt.encode(payload, "x" * 32, algorithm="HS256", headers=headers)
    for token in (wrong_key, wrong_algorithm, "not-a-token"):
        with pytest.raises(InvalidMachineAccessTokenError):
            verifier.verify(token)


@pytest.mark.parametrize("iat_offset,exp_offset", [(-120, -1), (60, 180), (0, 301), (60, 60)])
def test_rejects_invalid_lifetime(
    key: RSAPrivateKey,
    claims: MachineAccessTokenClaims,
    verifier: JwtAccessTokenVerifier,
    iat_offset: int,
    exp_offset: int,
) -> None:
    invalid = replace(
        claims,
        issued_at=claims.issued_at + iat_offset,
        expires_at=claims.issued_at + exp_offset,
    )
    signer = JwtAccessTokenSigner(private_key=key, key_id="key-1", mapper=JwtClaimsMapper())
    with pytest.raises(InvalidMachineAccessTokenError):
        verifier.verify(signer.sign(invalid))


def test_key_rotation_overlap_and_removal(
    key: RSAPrivateKey, claims: MachineAccessTokenClaims
) -> None:
    next_key = generate_private_key(public_exponent=65537, key_size=2048)
    mapper = JwtClaimsMapper()
    old = JwtAccessTokenSigner(private_key=key, key_id="old", mapper=mapper).sign(claims)
    new = JwtAccessTokenSigner(private_key=next_key, key_id="new", mapper=mapper).sign(claims)
    overlap = JwtAccessTokenVerifier(
        public_keys={"old": key.public_key(), "new": next_key.public_key()},
        issuer=claims.issuer,
        audience=claims.audience,
        mapper=mapper,
    )
    assert overlap.verify(old) == claims
    assert overlap.verify(new) == claims
    rotated = JwtAccessTokenVerifier(
        public_keys={"new": next_key.public_key()},
        issuer=claims.issuer,
        audience=claims.audience,
        mapper=mapper,
    )
    with pytest.raises(InvalidMachineAccessTokenError):
        rotated.verify(old)
    assert rotated.verify(new) == claims
