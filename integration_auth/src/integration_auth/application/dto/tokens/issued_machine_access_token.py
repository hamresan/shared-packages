"""Machine access-token response; never expose the bearer secret in repr."""

from dataclasses import dataclass, field

from integration_auth.domain.value_objects import Permission


@dataclass(frozen=True, slots=True)
class IssuedMachineAccessToken:
    access_token: str = field(repr=False)
    expires_in: int
    permissions: frozenset[Permission]
    token_type: str = "Bearer"
