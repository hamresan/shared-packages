from sqlalchemy.exc import IntegrityError


def is_identity_conflict(error: IntegrityError) -> bool:
    """Recognize only the destination uniqueness constraint, not unrelated failures."""
    constraint = "uq_identity_user_identities_type_normalized_value"
    original = error.orig
    cause = getattr(original, "__cause__", None)
    if getattr(original, "constraint_name", None) == constraint:
        return True
    if getattr(cause, "constraint_name", None) == constraint:
        return True
    return str(original) == (
        "UNIQUE constraint failed: identity_user_identities.type, "
        "identity_user_identities.normalized_value"
    )
