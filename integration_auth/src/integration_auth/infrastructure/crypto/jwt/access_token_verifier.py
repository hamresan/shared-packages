"""RS256 JWT verification using only host-trusted public keys."""

from collections.abc import Mapping
from typing import cast

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt.exceptions import PyJWTError

from integration_auth.application.contracts.tokens import AccessTokenVerifier
from integration_auth.application.dto.tokens import MachineAccessTokenClaims
from integration_auth.application.errors.tokens import InvalidMachineAccessTokenError
from integration_auth.infrastructure.crypto.jwt.claims_mapper import (
    REQUIRED_CLAIMS,
    JwtClaimsMapper,
)


class JwtAccessTokenVerifier(AccessTokenVerifier):
    """Verify a single expected issuer and audience, not live credential status."""

    def __init__(
        self,
        *,
        public_keys: Mapping[str, RSAPublicKey],
        issuer: str,
        audience: str,
        mapper: JwtClaimsMapper,
        max_lifetime_seconds: int = 300,
        leeway_seconds: int = 0,
    ) -> None:
        if not issuer or not audience or not public_keys:
            raise ValueError("Issuer, audience and trusted keys are required")
        if any(
            not kid or kid != kid.strip() or key.key_size < 2048 for kid, key in public_keys.items()
        ):
            raise ValueError("Invalid verification key configuration")
        if max_lifetime_seconds <= 0 or not 0 <= leeway_seconds <= 30:
            raise ValueError("Invalid token lifetime configuration")
        self._public_keys = dict(public_keys)
        self._issuer = issuer
        self._audience = audience
        self._mapper = mapper
        self._max_lifetime_seconds = max_lifetime_seconds
        self._leeway_seconds = leeway_seconds

    def verify(self, token: str) -> MachineAccessTokenClaims:
        try:
            header = cast(Mapping[str, object], jwt.get_unverified_header(token))
            if header.get("typ") not in ("at+jwt", "application/at+jwt"):
                raise ValueError("Unexpected token type")
            if header.get("alg") != "RS256" or "crit" in header:
                raise ValueError("Unexpected signing algorithm or critical header")
            key_id = header.get("kid")
            if not isinstance(key_id, str) or key_id not in self._public_keys:
                raise ValueError("Unknown signing key")
            payload = cast(
                Mapping[str, object],
                jwt.decode(
                    token,
                    self._public_keys[key_id],
                    algorithms=["RS256"],
                    issuer=self._issuer,
                    audience=self._audience,
                    options={"require": list(REQUIRED_CLAIMS), "strict_aud": True},
                    leeway=self._leeway_seconds,
                ),
            )
            claims = self._mapper.from_payload(payload)
            if claims.expires_at - claims.issued_at > self._max_lifetime_seconds:
                raise ValueError("Token lifetime exceeds allowed maximum")
        except (PyJWTError, KeyError, TypeError, ValueError, OverflowError):
            raise InvalidMachineAccessTokenError("Invalid machine access token") from None
        return claims
