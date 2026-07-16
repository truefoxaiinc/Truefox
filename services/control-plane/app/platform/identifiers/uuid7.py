from uuid import UUID

from uuid6 import uuid7


def new_uuid7() -> UUID:
    """Generate an application-owned, time-ordered UUIDv7 identifier."""
    return uuid7()
