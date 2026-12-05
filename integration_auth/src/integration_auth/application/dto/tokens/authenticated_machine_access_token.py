"""Only effective, current authority is returned to the resource server."""

from dataclasses import dataclass

from integration_auth.domain.entities import IntegrationPrincipal
from integration_auth.domain.value_objects import IntegrationCredentialId


@dataclass(frozen=True, slots=True)
class AuthenticatedMachineAccessToken:
    principal: IntegrationPrincipal
    credential_id: IntegrationCredentialId
    audience: str
    token_id: str
    expires_at: int
