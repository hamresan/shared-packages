"""Focused policy checks, independent of cryptographic adapters."""

from dataclasses import replace

import pytest

from integration_auth.application.policies.tokens import MachineTokenPolicy
from integration_auth.domain.value_objects import Permission


def test_policy_rejects_unbounded_or_empty_configuration() -> None:
    policy = MachineTokenPolicy(
        "https://issuer.example", "https://resource.example", frozenset({Permission("read")})
    )
    assert policy.lifetime_seconds == 300
    with pytest.raises(ValueError):
        replace(policy, lifetime_seconds=3601)
    with pytest.raises(ValueError):
        replace(policy, lifetime_seconds=0)
    with pytest.raises(ValueError):
        replace(policy, allowed_permissions=frozenset())
    with pytest.raises(ValueError):
        replace(policy, audience=" ")
