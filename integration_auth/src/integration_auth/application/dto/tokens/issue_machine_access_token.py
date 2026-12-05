"""Input for the trusted host's machine-token issuance use case."""

from dataclasses import dataclass, field

from integration_auth.domain.value_objects import IntegrationClientId, IntegrationScope, Permission


@dataclass(frozen=True, slots=True)
class IssueMachineAccessToken:
    client_id: IntegrationClientId
    secret: bytes = field(repr=False)
    audience: str
    permissions: frozenset[Permission]
    scopes: frozenset[IntegrationScope]
