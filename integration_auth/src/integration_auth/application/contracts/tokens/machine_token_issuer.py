"""Authenticated machine-token issuance boundary for host adapters."""

from typing import Protocol

from integration_auth.application.dto.tokens import (
    IssuedMachineAccessToken,
    IssueMachineAccessToken,
)


class MachineTokenIssuer(Protocol):
    async def issue(self, request: IssueMachineAccessToken) -> IssuedMachineAccessToken: ...
