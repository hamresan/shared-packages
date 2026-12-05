"""Machine token signing contract."""

from typing import Protocol

from integration_auth.application.dto.tokens import MachineAccessTokenClaims


class AccessTokenSigner(Protocol):
    """Sign claims already authorized by the trusted application layer."""

    def sign(self, claims: MachineAccessTokenClaims) -> str: ...
