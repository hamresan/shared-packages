"""Verification boundary for purpose-specific OAuth client secrets."""

from typing import Protocol

from integration_auth.domain.value_objects import IntegrationCredentialId


class OAuthClientSecretVerifier(Protocol):
    """Check a secret against an OAuth-only credential, without recovering it."""

    async def verify(self, credential_id: IntegrationCredentialId, secret: bytes) -> bool: ...
