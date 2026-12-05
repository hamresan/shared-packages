"""Trusted per-resource token settings and grant/lifetime policy."""

from dataclasses import dataclass

from integration_auth.application.dto.tokens import (
    IssueMachineAccessToken,
    MachineAccessTokenClaims,
)
from integration_auth.application.errors.authentication import InvalidOAuthClientError
from integration_auth.application.errors.tokens import (
    InvalidMachineAccessTokenError,
    InvalidTokenAudienceError,
    InvalidTokenGrantError,
)
from integration_auth.domain.entities import IntegrationCredential, IntegrationPrincipal
from integration_auth.domain.value_objects import Permission


@dataclass(frozen=True, slots=True)
class MachineTokenPolicy:
    """One configured issuer/resource pair; the host owns resource relationships."""

    issuer: str
    audience: str
    allowed_permissions: frozenset[Permission]
    lifetime_seconds: int = 300

    def __post_init__(self) -> None:
        if any(not value or value != value.strip() for value in (self.issuer, self.audience)):
            raise ValueError("Issuer and audience must be nonempty")
        if not self.allowed_permissions or not 1 <= self.lifetime_seconds <= 3600:
            raise ValueError("Invalid machine token policy")

    def require_requested_grants(
        self,
        request: IssueMachineAccessToken,
        authenticated: IntegrationPrincipal,
        current: IntegrationPrincipal,
    ) -> None:
        if request.audience != self.audience:
            raise InvalidTokenAudienceError("Invalid token audience")
        if (
            not request.permissions
            or not request.permissions <= self.allowed_permissions
            or not request.permissions <= authenticated.permissions
            or not request.permissions <= current.permissions
            or not request.scopes <= authenticated.scopes
            or not request.scopes <= current.scopes
        ):
            raise InvalidTokenGrantError("Invalid token grant")

    def expiration(self, now: int, credential: IntegrationCredential) -> int:
        expires_at = now + self.lifetime_seconds
        if credential.expires_at is not None:
            expires_at = min(expires_at, int(credential.expires_at.timestamp()))
        if now < 0 or expires_at <= now:
            raise InvalidOAuthClientError("Invalid OAuth client")
        return expires_at

    def require_current_token(
        self, claims: MachineAccessTokenClaims, credential: IntegrationCredential, now: int
    ) -> None:
        if (
            claims.issuer != self.issuer
            or claims.audience != self.audience
            or not 0 <= claims.issued_at <= now < claims.expires_at
            or claims.expires_at - claims.issued_at > self.lifetime_seconds
            or claims.issued_at < int(credential.issued_at.timestamp())
            or (
                credential.expires_at is not None
                and now >= int(credential.expires_at.timestamp())
            )
        ):
            raise InvalidMachineAccessTokenError("Invalid machine access token")

    def effective_principal(
        self, claims: MachineAccessTokenClaims, current: IntegrationPrincipal
    ) -> IntegrationPrincipal:
        return IntegrationPrincipal(
            client_id=current.client_id,
            permissions=claims.permissions & current.permissions & self.allowed_permissions,
            scopes=claims.scopes & current.scopes,
        )
