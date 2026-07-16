from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.platform.identifiers import new_uuid7
from app.platform.messaging.outbox.models import OutboxMessageModel


def record_outbox(
    session: AsyncSession,
    *,
    organization_id: UUID | None,
    event_type: str,
    aggregate_type: str,
    aggregate_id: UUID,
    correlation_id: str,
    state: dict[str, object],
) -> None:
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "aggregate_id": str(aggregate_id),
        "occurred_at": now.isoformat(),
        "correlation_id": correlation_id,
        **state,
    }
    if organization_id is not None:
        payload["organization_id"] = str(organization_id)
    session.add(
        OutboxMessageModel(
            id=new_uuid7(),
            organization_id=organization_id,
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            schema_version=1,
            payload=payload,
            occurred_at=now,
            created_at=now,
            published_at=None,
            attempt_count=0,
            last_error=None,
        )
    )
