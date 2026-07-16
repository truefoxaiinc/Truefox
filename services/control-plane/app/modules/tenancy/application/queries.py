import base64
from uuid import UUID

from app.modules.tenancy.domain.errors import InvalidCursorError


def encode_cursor(identifier: UUID) -> str:
    return base64.urlsafe_b64encode(identifier.bytes).rstrip(b"=").decode("ascii")


def decode_cursor(cursor: str | None) -> UUID | None:
    if cursor is None:
        return None
    if len(cursor) > 24:
        raise InvalidCursorError("cursor is malformed")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        if len(raw) != 16:
            raise ValueError
        return UUID(bytes=raw)
    except (ValueError, UnicodeError) as exc:
        raise InvalidCursorError("cursor is malformed") from exc
