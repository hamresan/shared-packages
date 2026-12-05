"""Resolve current authority only after a trusted client/token proof."""

from integration_auth.application.contracts.authentication import (
    Clock,
    IntegrationClientRepository,
    IntegrationCredentialRepository,
)
from integration_auth.application.contracts.authentication.current_oauth_client_reader import (
    CurrentOAuthClientReader,
)
from integration_auth.application.dto.authentication.authenticated_oauth_client import (
    AuthenticatedOAuthClient,
)
from integration_auth.application.errors.authentication import InvalidOAuthClientError
from integration_auth.application.mappers.authentication import IntegrationPrincipalMapper
from integration_auth.domain.policies import CredentialAuthenticationPolicy
from integration_auth.domain.value_objects import IntegrationClientId, IntegrationCredentialId


class CurrentOAuthClientResolver(CurrentOAuthClientReader):
    """Read the exact OAuth credential, not any active credential of the client.

    Compose with the OAuth-only repository. This resolver is not authentication by itself.
    """

    def __init__(
        self,
        *,
        clients: IntegrationClientRepository,
        credentials: IntegrationCredentialRepository,
        clock: Clock,
        policy: CredentialAuthenticationPolicy,
        principal_mapper: IntegrationPrincipalMapper,
    ) -> None:
        self._clients = clients
        self._credentials = credentials
        self._clock = clock
        self._policy = policy
        self._principal_mapper = principal_mapper

    async def resolve(
        self, client_id: IntegrationClientId, credential_id: IntegrationCredentialId
    ) -> AuthenticatedOAuthClient:
        client = await self._clients.get_by_id(client_id)
        if client is None or client.client_id != client_id:
            raise InvalidOAuthClientError("Invalid OAuth client")
        candidates = await self._credentials.list_for_client(client_id)
        now = self._clock.now_timestamp()
        matches = tuple(
            credential
            for credential in candidates
            if credential.credential_id == credential_id
            and self._policy.allows(
                credential=credential, client_id=client_id, current_timestamp=now
            )
        )
        if len(matches) != 1:
            raise InvalidOAuthClientError("Invalid OAuth client")
        return AuthenticatedOAuthClient(
            principal=self._principal_mapper.from_client(client), credential=matches[0]
        )
