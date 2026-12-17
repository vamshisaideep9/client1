"""Partial UNIQUE on loan_applications (client_profile_uuid, loan_type_id): one
active application per Loan profile per loan type (client feedback round 5,
item 15), enforced by migration f227a2b3c4db's
`uq_loan_applications_client_loan_type_active` index
(`WHERE status NOT IN ('closed', 'rejected', 'disbursed')`). It replaced
2b3c4d5e6f7a's one-active-application-per-profile index.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models.lead import Lead, LeadOrigin, LeadStatus
from app.models.loan import LOAN_APPLICATION_ACTIVE_PER_TYPE_INDEX, LoanApplication, LoanStatus
from conftest import full_registration, unique_mobile


async def _client_profile_uuid(mobile: str) -> uuid.UUID:
    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        row = (
            await db.execute(
                text(
                    "SELECT cp.id FROM client_profiles cp "
                    "JOIN auth_users u ON u.id = cp.auth_user_uuid "
                    "WHERE u.mobile = :m AND cp.business_line = 'loans'"
                ),
                {"m": mobile},
            )
        ).fetchone()
        assert row is not None, f"no loans client_profile for {mobile}"
        return row[0]


async def _seed_lead(client_profile_uuid: uuid.UUID) -> uuid.UUID:
    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        lead = Lead(
            mobile=unique_mobile(),
            business_line="loans",
            client_profile_uuid=client_profile_uuid,
            status=LeadStatus.CONVERTED,
            origin=LeadOrigin.DIRECT,
        )
        db.add(lead)
        await db.commit()
        return lead.id


async def _loan_type_ids(count: int = 1) -> list[uuid.UUID]:
    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        rows = (
            await db.execute(text("SELECT id FROM loan_types ORDER BY name LIMIT :n"), {"n": count})
        ).fetchall()
        assert len(rows) == count, "loan_types seed missing — run migration 1a2b3c4d5e6f"
        return [row[0] for row in rows]


async def _insert(cpu: uuid.UUID, loan_type_id: uuid.UUID, status: LoanStatus) -> None:
    import app.db.session as _session_mod

    lead_id = await _seed_lead(cpu)
    async with _session_mod.AsyncSessionLocal() as db:
        db.add(
            LoanApplication(
                lead_uuid=lead_id,
                client_profile_uuid=cpu,
                business_line="loans",
                loan_type_id=loan_type_id,
                status=status,
            )
        )
        await db.commit()


@pytest.mark.asyncio
async def test_second_active_application_of_the_same_type_rejected(client: AsyncClient) -> None:
    _, mobile = await full_registration(client, lines=["loans"])
    cpu = await _client_profile_uuid(mobile)
    (loan_type_id,) = await _loan_type_ids()

    await _insert(cpu, loan_type_id, LoanStatus.NEW)
    with pytest.raises(IntegrityError) as raised:
        await _insert(cpu, loan_type_id, LoanStatus.ON_HOLD)
    assert (
        getattr(raised.value.orig.__cause__, "constraint_name", None)
        == LOAN_APPLICATION_ACTIVE_PER_TYPE_INDEX
    )


@pytest.mark.asyncio
async def test_active_applications_of_different_types_coexist(client: AsyncClient) -> None:
    _, mobile = await full_registration(client, lines=["loans"])
    cpu = await _client_profile_uuid(mobile)
    first_type, second_type = await _loan_type_ids(2)

    await _insert(cpu, first_type, LoanStatus.SUBMITTED_TO_BANK)
    await _insert(cpu, second_type, LoanStatus.NEW)  # must not raise


@pytest.mark.asyncio
@pytest.mark.parametrize("finished", [LoanStatus.CLOSED, LoanStatus.REJECTED, LoanStatus.DISBURSED])
async def test_new_application_allowed_after_previous_finished(
    client: AsyncClient, finished: LoanStatus
) -> None:
    _, mobile = await full_registration(client, lines=["loans"])
    cpu = await _client_profile_uuid(mobile)
    (loan_type_id,) = await _loan_type_ids()

    # A finished journey (disbursed counts as finished) does not block a
    # fresh active one of the same loan type.
    await _insert(cpu, loan_type_id, finished)
    await _insert(cpu, loan_type_id, LoanStatus.NEW)  # must not raise


@pytest.mark.asyncio
async def test_only_the_per_type_index_remains() -> None:
    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        names = set(
            (
                await db.execute(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = 'public' AND tablename = 'loan_applications'"
                    )
                )
            ).scalars()
        )
    assert LOAN_APPLICATION_ACTIVE_PER_TYPE_INDEX in names
    assert "uq_loan_applications_client_profile_active" not in names


@pytest.mark.asyncio
async def test_downgrade_refuses_while_a_client_has_two_active_applications(
    monkeypatch,
) -> None:
    """The rollback cannot restore one active application per profile while a
    Client legitimately holds two; it must say so instead of failing on the
    index build. Runs against a temporary shadow table, so the guard reads
    only these rows and the real index is never touched."""
    import app.db.session as _session_mod

    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "alembic"))
    migration = ScriptDirectory.from_config(config).get_revision("f227a2b3c4db").module
    client_profile, first_type, second_type = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    async with _session_mod.AsyncSessionLocal() as db:
        connection = await db.connection()

        def verify(sync_connection) -> None:
            sync_connection.execute(
                text(
                    "CREATE TEMP TABLE loan_applications (client_profile_uuid uuid, "
                    "loan_type_id uuid, status text) ON COMMIT DROP"
                )
            )
            sync_connection.execute(
                text(
                    "INSERT INTO loan_applications VALUES "
                    "(:cp, :first, 'under_review'), (:cp, :second, 'new'), "
                    "(:cp, :first, 'closed')"
                ),
                {"cp": client_profile, "first": first_type, "second": second_type},
            )
            monkeypatch.setattr(
                migration, "op", Operations(MigrationContext.configure(sync_connection))
            )
            with pytest.raises(RuntimeError, match=r"1 Client profile\(s\)"):
                migration.downgrade()

        await connection.run_sync(verify)
        await db.rollback()
