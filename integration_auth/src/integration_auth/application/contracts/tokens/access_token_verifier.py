"""Machine token verification contract."""

from typing import Protocol

from integration_auth.application.dto.tokens import MachineAccessTokenClaims


class AccessTokenVerifier(Protocol):
    """Verify a token cryptographically, without granting live resource access."""

    def verify(self, token: str) -> MachineAccessTokenClaims: ...
