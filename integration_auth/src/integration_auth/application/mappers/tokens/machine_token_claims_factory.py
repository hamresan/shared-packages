"""Build claims from already authenticated and authorized machine authority."""

from integration_auth.application.contracts.tokens import TokenIdGenerator
from integration_auth.application.dto.authentication.authenticated_oauth_client import (
    AuthenticatedOAuthClient,
)
from integration_auth.application.dto.tokens import (
    IssueMachineAccessToken,
    MachineAccessTokenClaims,
)
from integration_auth.application.errors.authentication import InvalidOAuthClientError
from integration_auth.application.policies.tokens import MachineTokenPolicy


class MachineTokenClaimsFactory:
    def __init__(self, policy: MachineTokenPolicy, identifiers: TokenIdGenerator) -> None:
        self._policy = policy
        self._identifiers = identifiers

    def create(
        self,
        request: IssueMachineAccessToken,
        authenticated: AuthenticatedOAuthClient,
        current: AuthenticatedOAuthClient,
        now: int,
    ) -> MachineAccessTokenClaims:
        if (
            authenticated.principal.client_id != request.client_id
            or current.principal.client_id != request.client_id
            or authenticated.credential.client_id != request.client_id
            or current.credential.client_id != request.client_id
            or current.credential.credential_id != authenticated.credential.credential_id
            or current.credential.issued_at != authenticated.credential.issued_at
        ):
            raise InvalidOAuthClientError("Invalid OAuth client")
        self._policy.require_requested_grants(request, authenticated.principal, current.principal)
        return MachineAccessTokenClaims(
            issuer=self._policy.issuer,
            audience=self._policy.audience,
            client_id=request.client_id,
            credential_id=current.credential.credential_id,
            token_id=self._identifiers.generate(),
            issued_at=now,
            expires_at=self._policy.expiration(now, current.credential),
            permissions=request.permissions,
            scopes=request.scopes,
        )
