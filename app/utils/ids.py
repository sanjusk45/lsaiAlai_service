import uuid


def new_id(prefix: str = "") -> str:
    """Short random id with a readable prefix, e.g. ``sb_3f2a...`` for tracks."""
    return f"{prefix}{uuid.uuid4().hex[:20]}"
