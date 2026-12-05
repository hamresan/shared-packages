"""Token-format-independent machine access token claims."""

from dataclasses import dataclass

from integration_auth.domain.value_objects import (
    IntegrationClientId,
    IntegrationCredentialId,
    IntegrationScope,
    Permission,
)


@dataclass(frozen=True, slots=True)
class MachineAccessTokenClaims:
    """Trusted claims for signing, or claims returned after cryptographic verification.

    This is not a live authorization decision or a customer identity.
    """

    issuer: str
    audience: str
    client_id: IntegrationClientId
    credential_id: IntegrationCredentialId
    token_id: str
    issued_at: int
    expires_at: int
    permissions: frozenset[Permission]
    scopes: frozenset[IntegrationScope]
