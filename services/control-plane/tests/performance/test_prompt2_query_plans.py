from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.platform.identifiers import new_uuid7
from tests.fixtures.database import admin_database_url


@pytest.mark.integration
@pytest.mark.performance
@pytest.mark.asyncio
async def test_representative_tenancy_queries_use_available_indexes() -> None:
    engine = create_async_engine(admin_database_url())
    organizations = [new_uuid7() for _ in range(100)]
    users = [new_uuid7() for _ in range(1000)]
    memberships = [new_uuid7() for _ in range(2000)]
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE messaging.outbox_messages, audit.audit_records, "
                "tenancy.memberships, tenancy.organizations, identity.users CASCADE"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO identity.users "
                "(id,issuer,subject,status,created_at,updated_at,version) "
                "VALUES (:id,'performance',:subject,'active',:now,:now,1)"
            ),
            [
                {"id": identifier, "subject": f"user-{index}", "now": now}
                for index, identifier in enumerate(users)
            ],
        )
        await connection.execute(
            text(
                "INSERT INTO tenancy.organizations "
                "(id,slug,name,status,created_at,updated_at,version) "
                "VALUES (:id,:slug,:name,'active',:now,:now,1)"
            ),
            [
                {
                    "id": identifier,
                    "slug": f"performance-{index:03d}",
                    "name": f"Performance {index}",
                    "now": now,
                }
                for index, identifier in enumerate(organizations)
            ],
        )
        await connection.execute(
            text(
                "INSERT INTO tenancy.memberships "
                "(id,organization_id,user_id,status,created_at,updated_at,activated_at,version) "
                "VALUES (:id,:organization,:user,'active',:now,:now,:now,1)"
            ),
            [
                {
                    "id": memberships[index],
                    "organization": organizations[(index % 100 + index // 1000) % 100],
                    "user": users[index % 1000],
                    "now": now,
                }
                for index in range(2000)
            ],
        )
        await connection.execute(text("ANALYZE identity.users"))
        await connection.execute(text("ANALYZE tenancy.organizations"))
        await connection.execute(text("ANALYZE tenancy.memberships"))
        await connection.execute(text("SET LOCAL enable_seqscan = off"))
        principal_plan = "\n".join(
            (
                await connection.execute(
                    text(
                        "EXPLAIN (ANALYZE, COSTS OFF) "
                        "SELECT o.id FROM tenancy.organizations o "
                        "JOIN tenancy.memberships m ON m.organization_id=o.id "
                        "JOIN identity.users u ON u.id=m.user_id "
                        "WHERE u.id=:user AND u.status='active' "
                        "AND m.status='active' AND o.status='active' ORDER BY o.id LIMIT 25"
                    ),
                    {"user": users[0]},
                )
            ).scalars()
        )
        organization_plan = "\n".join(
            (
                await connection.execute(
                    text(
                        "EXPLAIN (ANALYZE, COSTS OFF) "
                        "SELECT * FROM tenancy.organizations WHERE id=:id"
                    ),
                    {"id": organizations[0]},
                )
            ).scalars()
        )
        membership_plan = "\n".join(
            (
                await connection.execute(
                    text(
                        "EXPLAIN (ANALYZE, COSTS OFF) SELECT * FROM tenancy.memberships "
                        "WHERE organization_id=:organization AND user_id=:user"
                    ),
                    {"organization": organizations[0], "user": users[0]},
                )
            ).scalars()
        )
    await engine.dispose()
    assert "ix_tenancy_memberships_user_status" in principal_plan or "Index Scan" in principal_plan
    assert "pk_organizations" in organization_plan or "Index Scan" in organization_plan
    assert (
        "uq_memberships_organization_id_user_id" in membership_plan
        or "Index Scan" in membership_plan
    )
