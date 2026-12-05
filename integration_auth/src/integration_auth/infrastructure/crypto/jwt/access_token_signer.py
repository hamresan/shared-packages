"""RS256 signing adapter backed by PyJWT."""

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

from integration_auth.application.contracts.tokens import AccessTokenSigner
from integration_auth.application.dto.tokens import MachineAccessTokenClaims
from integration_auth.infrastructure.crypto.jwt.claims_mapper import JwtClaimsMapper


class JwtAccessTokenSigner(AccessTokenSigner):
    """Sign preauthorized claims with a host-provided RSA private key."""

    def __init__(
        self, *, private_key: RSAPrivateKey, key_id: str, mapper: JwtClaimsMapper
    ) -> None:
        if private_key.key_size < 2048 or not key_id or key_id != key_id.strip():
            raise ValueError("Invalid signing key configuration")
        self._private_key = private_key
        self._key_id = key_id
        self._mapper = mapper

    def sign(self, claims: MachineAccessTokenClaims) -> str:
        return jwt.encode(
            self._mapper.to_payload(claims),
            self._private_key,
            algorithm="RS256",
            headers={"typ": "at+jwt", "kid": self._key_id},
        )
