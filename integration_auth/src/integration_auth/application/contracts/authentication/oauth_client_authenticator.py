"""Replaceable client-authentication boundary for token issuance."""

from typing import Protocol

from integration_auth.application.dto.authentication.authenticated_oauth_client import (
    AuthenticatedOAuthClient,
)
from integration_auth.domain.value_objects import IntegrationClientId


class OAuthClientAuthenticator(Protocol):
    async def authenticate(
        self, client_id: IntegrationClientId, secret: bytes
    ) -> AuthenticatedOAuthClient: ...
