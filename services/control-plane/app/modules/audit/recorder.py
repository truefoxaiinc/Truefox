from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.persistence.models import AuditRecordModel
from app.platform.identifiers import new_uuid7


def record_audit(
    session: AsyncSession,
    *,
    organization_id: UUID | None,
    actor_user_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: UUID | None,
    correlation_id: str,
    before_state: dict[str, object] | None = None,
    after_state: dict[str, object] | None = None,
) -> None:
    session.add(
        AuditRecordModel(
            id=new_uuid7(),
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            before_state=before_state,
            after_state=after_state,
            correlation_id=correlation_id,
            occurred_at=datetime.now(UTC),
            metadata_json={},
        )
    )
