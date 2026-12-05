"""Authenticate the client, authorize the requested grant and issue a token."""

from integration_auth.application.contracts.authentication import Clock
from integration_auth.application.contracts.authentication.current_oauth_client_reader import (
    CurrentOAuthClientReader,
)
from integration_auth.application.contracts.authentication.oauth_client_authenticator import (
    OAuthClientAuthenticator,
)
from integration_auth.application.contracts.tokens import AccessTokenSigner, MachineTokenIssuer
from integration_auth.application.dto.tokens import (
    IssuedMachineAccessToken,
    IssueMachineAccessToken,
)
from integration_auth.application.mappers.tokens import MachineTokenClaimsFactory


class IssueMachineAccessTokenService(MachineTokenIssuer):
    def __init__(
        self,
        *,
        authenticator: OAuthClientAuthenticator,
        current_client: CurrentOAuthClientReader,
        claims_factory: MachineTokenClaimsFactory,
        signer: AccessTokenSigner,
        clock: Clock,
    ) -> None:
        self._authenticator = authenticator
        self._current_client = current_client
        self._claims_factory = claims_factory
        self._signer = signer
        self._clock = clock

    async def issue(self, request: IssueMachineAccessToken) -> IssuedMachineAccessToken:
        authenticated = await self._authenticator.authenticate(request.client_id, request.secret)
        current = await self._current_client.resolve(
            request.client_id, authenticated.credential.credential_id
        )
        now = self._clock.now_timestamp()
        claims = self._claims_factory.create(request, authenticated, current, now)
        return IssuedMachineAccessToken(
            access_token=self._signer.sign(claims),
            expires_in=claims.expires_at - now,
            permissions=claims.permissions,
        )
