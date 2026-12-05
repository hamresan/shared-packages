"""Machine-secret generation and one-way verification tests."""

import pytest

from integration_auth.infrastructure.security import (
    OAuthClientSecretGenerator,
    OAuthClientSecretHasher,
)


def test_generated_secret_is_printable_unique_and_verified_by_digest() -> None:
    generator = OAuthClientSecretGenerator()
    hasher = OAuthClientSecretHasher()
    first = generator.generate()
    second = generator.generate()
    assert len(first) == 43
    assert first != second
    digest = hasher.protect(first)
    assert len(digest.value) == 32
    assert first != digest.value
    assert first.decode() not in repr(digest)
    assert hasher.matches(first, digest.value)
    assert not hasher.matches(second, digest.value)
    assert not hasher.matches(digest.value, digest.value)
    assert not hasher.matches(first, b"bad")


def test_protector_refuses_non_machine_secret() -> None:
    with pytest.raises(ValueError, match="Invalid generated client secret format"):
        OAuthClientSecretHasher().protect(b"human-password")
