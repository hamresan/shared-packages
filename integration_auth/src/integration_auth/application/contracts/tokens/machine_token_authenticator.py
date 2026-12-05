"""Live machine-token authentication boundary for host adapters."""

from typing import Protocol

from integration_auth.application.dto.tokens import AuthenticatedMachineAccessToken


class MachineTokenAuthenticator(Protocol):
    async def authenticate(self, token: str) -> AuthenticatedMachineAccessToken: ...
