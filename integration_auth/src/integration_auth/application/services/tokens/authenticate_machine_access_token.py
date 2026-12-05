"""Cryptographic verification followed by mandatory live OAuth authority checks."""

from integration_auth.application.contracts.authentication import Clock
from integration_auth.application.contracts.authentication.current_oauth_client_reader import (
    CurrentOAuthClientReader,
)
from integration_auth.application.contracts.tokens import (
    AccessTokenVerifier,
    MachineTokenAuthenticator,
)
from integration_auth.application.dto.tokens import AuthenticatedMachineAccessToken
from integration_auth.application.errors.authentication import InvalidOAuthClientError
from integration_auth.application.errors.tokens import InvalidMachineAccessTokenError
from integration_auth.application.policies.tokens import MachineTokenPolicy


class AuthenticateMachineAccessTokenService(MachineTokenAuthenticator):
    """Return narrowed authority; callers must still authorize each operation."""

    def __init__(
        self,
        *,
        verifier: AccessTokenVerifier,
        current_client: CurrentOAuthClientReader,
        policy: MachineTokenPolicy,
        clock: Clock,
    ) -> None:
        self._verifier = verifier
        self._current_client = current_client
        self._policy = policy
        self._clock = clock

    async def authenticate(self, token: str) -> AuthenticatedMachineAccessToken:
        claims = self._verifier.verify(token)
        try:
            current = await self._current_client.resolve(claims.client_id, claims.credential_id)
        except InvalidOAuthClientError:
            raise InvalidMachineAccessTokenError("Invalid machine access token") from None
        self._policy.require_current_token(claims, current.credential, self._clock.now_timestamp())
        return AuthenticatedMachineAccessToken(
            principal=self._policy.effective_principal(claims, current.principal),
            credential_id=claims.credential_id,
            audience=claims.audience,
            token_id=claims.token_id,
            expires_at=claims.expires_at,
        )
