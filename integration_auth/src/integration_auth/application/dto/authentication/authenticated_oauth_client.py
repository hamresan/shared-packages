"""An authenticated machine and the exact credential that proved its identity."""

from dataclasses import dataclass

from integration_auth.domain.entities import IntegrationCredential, IntegrationPrincipal


@dataclass(frozen=True, slots=True)
class AuthenticatedOAuthClient:
    principal: IntegrationPrincipal
    credential: IntegrationCredential
