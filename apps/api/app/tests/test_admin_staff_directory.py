"""GET /api/v1/admin/users staff filters — the Teams page's All staff view (round 6).

Covers: `staff_only`, `department` (a dual-line profile matches either line),
`product_id` and `team_manager` all run in the query and narrow `total`; a staff
`role` combines with them on the same profile; each team in `role_profiles`
names its manager; an archived team no longer matches its manager; a delegated
Admin still gets no staff (`staff_excluded`) and a Sub Admin is refused; bad
filter values are rejected.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.tests.test_admin_hierarchy_api import (
    _additional_admin,
    _grant_powers,
    _headers,
    _primary_admin,
    _sub_admin,
)
from app.tests.test_staff_teams_api import seed_line_staff, seed_team
from conftest import full_registration


async def _rename_user_of_profile(profile_id: uuid.UUID, first_name: str) -> None:
    import app.db.session as session_mod
    from app.models.profile import StaffProfile
    from app.models.user import User

    async with session_mod.AsyncSessionLocal() as db:
        profile = await db.get(StaffProfile, profile_id)
        await db.execute(
            update(User).where(User.id == profile.auth_user_uuid).values(first_name=first_name)
        )
        await db.commit()


async def _rename_user(mobile: str, first_name: str) -> None:
    import app.db.session as session_mod
    from app.models.user import User

    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.mobile == mobile).values(first_name=first_name))
        await db.commit()


async def _product() -> uuid.UUID:
    import app.db.session as session_mod
    from app.models.loan import LoanType

    async with session_mod.AsyncSessionLocal() as db:
        row = LoanType(
            name=f"directory-{uuid.uuid4().hex}",
            label=f"Directory {uuid.uuid4().hex[:6]}",
            active=True,
            category="loan",
        )
        db.add(row)
        await db.commit()
        return row.id


async def _specialize(profile_id: uuid.UUID, product_id: uuid.UUID) -> None:
    import app.db.session as session_mod
    from app.models.profile import StaffProfile

    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            update(StaffProfile)
            .where(StaffProfile.id == profile_id)
            .values(loan_specialty_id=product_id)
        )
        await db.commit()


async def _names(client: AsyncClient, token: str, **params) -> tuple[set[str], int, dict]:
    res = await client.get(
        "/api/v1/admin/users", params={"limit": 200, **params}, headers=_headers(token)
    )
    assert res.status_code == 200, res.text
    body = res.json()
    return {user["first_name"] for user in body["users"]}, body["total"], body


@pytest.mark.asyncio
async def test_staff_filters_run_server_side_on_one_profile(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    tok = f"dir{uuid.uuid4().hex[:8]}"
    product = await _product()
    _, _, manager_id, _ = await _sub_admin(client)
    await _rename_user_of_profile(manager_id, f"{tok}manager")
    _, loans_caller = await seed_line_staff("telecaller", "loans", first_name=f"{tok}loans")
    _, dual_caller = await seed_line_staff("telecaller", "both", first_name=f"{tok}dual")
    _, estate_officer = await seed_line_staff("employee", "real_estate", first_name=f"{tok}estate")
    await _specialize(loans_caller, product)
    team_id = await seed_team(manager_id, [loans_caller, dual_caller])
    _, client_mobile = await full_registration(client)
    await _rename_user(client_mobile, f"{tok}client")

    everyone, _, _ = await _names(client, main_token, search=tok)
    assert f"{tok}client" in everyone

    staff, total, body = await _names(client, main_token, search=tok, staff_only="true")
    assert staff == {f"{tok}manager", f"{tok}loans", f"{tok}dual", f"{tok}estate"}
    assert total == 4
    assert body["staff_excluded"] is False

    loans, total, _ = await _names(client, main_token, search=tok, department="loans")
    assert loans == {f"{tok}loans", f"{tok}dual"}
    assert total == 2
    estate, _, _ = await _names(client, main_token, search=tok, department="real_estate")
    assert estate == {f"{tok}dual", f"{tok}estate"}

    specialists, total, _ = await _names(client, main_token, search=tok, product_id=str(product))
    assert specialists == {f"{tok}loans"}
    assert total == 1

    managed, _, body = await _names(client, main_token, search=tok, team_manager=str(manager_id))
    assert managed == {f"{tok}loans", f"{tok}dual"}
    loans_row = next(u for u in body["users"] if u["first_name"] == f"{tok}loans")
    [profile] = loans_row["role_profiles"]
    assert profile["loan_specialty_id"] == str(product)
    [team] = profile["teams"]
    assert team["manager_staff_profile_uuid"] == str(manager_id)
    assert team["manager_name"].startswith(f"{tok}manager")

    # The manager's own row lists the team they run, with themselves as manager.
    manager_row = next(
        u
        for u in (await _names(client, main_token, search=tok, role="sub_admin"))[2]["users"]
        if u["first_name"] == f"{tok}manager"
    )
    assert manager_row["role_profiles"][0]["teams"][0]["manager_staff_profile_uuid"] == str(
        manager_id
    )

    # A staff role joins the same profile as the other filters.
    dual_only, _, _ = await _names(
        client, main_token, search=tok, role="telecaller", department="real_estate"
    )
    assert dual_only == {f"{tok}dual"}
    nobody, total, _ = await _names(
        client, main_token, search=tok, role="employee", team_manager=str(manager_id)
    )
    assert nobody == set() and total == 0
    # A Client role and staff_only both apply: the Sub Admin registered as a
    # Client first, the plain Client has no staff profile.
    both, _, _ = await _names(client, main_token, search=tok, role="client", staff_only="true")
    assert both == {f"{tok}manager"}

    # Archiving the team ends the manager filter's match.
    import app.db.session as session_mod
    from app.models.staff_team import StaffTeam

    async with session_mod.AsyncSessionLocal() as db:
        team = await db.get(StaffTeam, team_id)
        team.archived_at = team.created_at
        await db.commit()
    archived, total, _ = await _names(client, main_token, search=tok, team_manager=str(manager_id))
    assert archived == set() and total == 0


@pytest.mark.asyncio
async def test_delegated_admin_still_gets_no_staff_and_sub_admin_is_refused(
    client: AsyncClient,
) -> None:
    main_token, _, _ = await _primary_admin(client)
    tok = f"dir{uuid.uuid4().hex[:8]}"
    await seed_line_staff("telecaller", "loans", first_name=f"{tok}caller")
    _, client_mobile = await full_registration(client)
    await _rename_user(client_mobile, f"{tok}client")

    other_token, _, admin_id = await _additional_admin(client)
    await _grant_powers(
        client,
        _headers(main_token),
        admin_id,
        [{"action": "admin.list_users", "scope": "platform"}],
    )
    staff, total, body = await _names(client, other_token, search=tok, staff_only="true")
    assert staff == set() and total == 0
    assert body["staff_excluded"] is True
    filtered, total, _ = await _names(client, other_token, search=tok, department="loans")
    assert filtered == set() and total == 0
    everyone, _, body = await _names(client, other_token, search=tok)
    assert everyone == {f"{tok}client"}
    assert body["staff_excluded"] is True

    sub_token, *_ = await _sub_admin(client)
    refused = await client.get(
        "/api/v1/admin/users", params={"staff_only": "true"}, headers=_headers(sub_token)
    )
    assert refused.status_code == 403


@pytest.mark.asyncio
async def test_staff_filter_values_are_validated(client: AsyncClient) -> None:
    main_token, _, _ = await _primary_admin(client)
    for params in (
        {"department": "both"},
        {"department": "everything"},
        {"product_id": "not-a-uuid"},
        {"team_manager": "not-a-uuid"},
    ):
        res = await client.get("/api/v1/admin/users", params=params, headers=_headers(main_token))
        assert res.status_code == 422, (params, res.text)
