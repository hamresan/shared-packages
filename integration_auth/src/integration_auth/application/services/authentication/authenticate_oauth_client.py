"""Authenticate OAuth clients against the dedicated client-secret credential store."""

from integration_auth.application.contracts.authentication import (
    Clock,
    IntegrationClientRepository,
    IntegrationCredentialRepository,
)
from integration_auth.application.contracts.authentication.oauth_client_authenticator import (
    OAuthClientAuthenticator,
)
from integration_auth.application.contracts.authentication.oauth_client_secret_verifier import (
    OAuthClientSecretVerifier,
)
from integration_auth.application.dto.authentication.authenticated_oauth_client import (
    AuthenticatedOAuthClient,
)
from integration_auth.application.errors.authentication import InvalidOAuthClientError
from integration_auth.application.mappers.authentication import IntegrationPrincipalMapper
from integration_auth.domain.entities import IntegrationCredential
from integration_auth.domain.policies import CredentialAuthenticationPolicy
from integration_auth.domain.value_objects import IntegrationClientId


class AuthenticateOAuthClientService(OAuthClientAuthenticator):
    """Orchestrate secret verification and retain exact credential provenance."""

    def __init__(
        self,
        *,
        clients: IntegrationClientRepository,
        credentials: IntegrationCredentialRepository,
        verifier: OAuthClientSecretVerifier,
        clock: Clock,
        policy: CredentialAuthenticationPolicy,
        principal_mapper: IntegrationPrincipalMapper,
    ) -> None:
        self._clients = clients
        self._credentials = credentials
        self._verifier = verifier
        self._clock = clock
        self._policy = policy
        self._principal_mapper = principal_mapper

    async def authenticate(
        self, client_id: IntegrationClientId, secret: bytes
    ) -> AuthenticatedOAuthClient:
        client = await self._clients.get_by_id(client_id)
        if client is None:
            raise InvalidOAuthClientError("Invalid OAuth client")
        now = self._clock.now_timestamp()
        matches: list[IntegrationCredential] = []
        for credential in await self._credentials.list_for_client(client_id):
            if self._policy.allows(
                credential=credential, client_id=client_id, current_timestamp=now
            ) and await self._verifier.verify(credential.credential_id, secret):
                matches.append(credential)
        if len(matches) != 1:
            raise InvalidOAuthClientError("Invalid OAuth client")
        return AuthenticatedOAuthClient(
            principal=self._principal_mapper.from_client(client),
            credential=matches[0],
        )
