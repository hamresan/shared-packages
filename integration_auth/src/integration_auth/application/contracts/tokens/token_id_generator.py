"""Unique token identifier generation boundary."""

from typing import Protocol


class TokenIdGenerator(Protocol):
    def generate(self) -> str: ...
