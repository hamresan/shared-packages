"""Unique token identifiers from the standard library."""

from uuid import uuid4

from integration_auth.application.contracts.tokens import TokenIdGenerator


class UuidTokenIdGenerator(TokenIdGenerator):
    def generate(self) -> str:
        return str(uuid4())
