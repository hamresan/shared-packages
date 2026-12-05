"""Current OAuth authority lookup after proof verification."""

from typing import Protocol

from integration_auth.application.dto.authentication.authenticated_oauth_client import (
    AuthenticatedOAuthClient,
)
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationCredentialId


class CurrentOAuthClientReader(Protocol):
    async def resolve(
        self, client_id: IntegrationClientId, credential_id: IntegrationCredentialId
    ) -> AuthenticatedOAuthClient: ...
