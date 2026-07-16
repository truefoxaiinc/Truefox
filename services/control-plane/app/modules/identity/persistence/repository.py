from typing import Protocol, cast
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.entities import UserIdentity
from app.modules.identity.domain.errors import IdentityConflictError
from app.modules.identity.persistence.mappings import to_domain, to_model
from app.modules.identity.persistence.models import UserModel


class IdentityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_external_identity(self, issuer: str, subject: str) -> UserIdentity | None:
        model = await self.session.scalar(
            select(UserModel).where(UserModel.issuer == issuer, UserModel.subject == subject)
        )
        return to_domain(model) if model else None

    async def get_by_id(self, user_id: UUID) -> UserIdentity | None:
        model = await self.session.get(UserModel, user_id)
        return to_domain(model) if model else None

    def add(self, entity: UserIdentity) -> None:
        self.session.add(to_model(entity))

    async def update(self, entity: UserIdentity, expected_version: int) -> None:
        result = cast(
            RowcountResult,
            await self.session.execute(
                update(UserModel)
                .where(UserModel.id == entity.id, UserModel.version == expected_version)
                .values(
                    status=entity.status.value,
                    disabled_at=entity.disabled_at,
                    updated_at=entity.updated_at,
                    version=entity.version,
                )
            ),
        )
        if result.rowcount != 1:
            raise IdentityConflictError("identity was concurrently modified")


class RowcountResult(Protocol):
    rowcount: int
