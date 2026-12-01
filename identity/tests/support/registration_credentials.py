def credential_hash(value: str) -> str:
    return f"hash:{value}"


def credential_matches(value: str, digest: str) -> bool:
    return digest == credential_hash(value)
