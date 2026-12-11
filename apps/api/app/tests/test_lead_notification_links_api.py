"""Lead and task notifications open that record, end to end (client round 5, item 10).

A Team Manager's moves, status edits and notes store notifications whose link
is the lead's (or, for an Officer, the task's) own page, for the new holder and
for the person who lost it. A status edit or note is ``lead_updated``, a label
added by migration f228a2b3c4dc: ``emit_notification`` is best-effort, so a
missing enum label would drop the row silently, and these tests read the
stored rows back. The link grants nothing: the previous holder's own endpoint
no longer returns the record, which the page shows as "no longer assigned".

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.tests.test_admin_hierarchy_api import _headers, _sub_admin
from app.tests.test_staff_teams_api import seed_line_staff, seed_team
from app.tests.test_team_manager_api import _seed_lead, _seed_task, _telecaller_team
from app.tests.test_team_manager_edits_api import _future, _staff_headers


async def _auth_uuid(profile_id: uuid.UUID) -> uuid.UUID:
    import app.db.session as session_mod
    from app.models.profile import StaffProfile

    async with session_mod.AsyncSessionLocal() as db:
        return (await db.get(StaffProfile, profile_id)).auth_user_uuid


async def _notices(user_uuid: uuid.UUID) -> list[tuple[str, str | None]]:
    import app.db.session as session_mod
    from app.models.notification import Notification

    async with session_mod.AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Notification.type, Notification.href)
            .where(Notification.user_uuid == user_uuid)
            .order_by(Notification.created_at)
        )
        return [(kind.value, href) for kind, href in rows.all()]


@pytest.mark.asyncio
async def test_manager_lead_move_links_the_lead_for_both_holders(client: AsyncClient) -> None:
    token, _, _, team_id, asha, bala, _ = await _telecaller_team(client)
    lead_id = await _seed_lead(asha, status="working")
    asha_auth, bala_auth = await _auth_uuid(asha), await _auth_uuid(bala)

    moved = await client.post(
        f"/api/v1/manager/teams/{team_id}/leads/{lead_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(bala)},
    )
    assert moved.status_code == 200, moved.text

    lead_page = f"/dashboard/leads/{lead_id}"
    assert await _notices(asha_auth) == [("lead_released", lead_page)]
    assert await _notices(bala_auth) == [("lead_assigned", lead_page)]

    # The link is only a destination: Asha's own endpoint no longer returns the
    # lead (her page says it is no longer assigned to her); Bala's does.
    lost = await client.get(
        f"/api/v1/telecaller/leads/{lead_id}", headers=_staff_headers(asha_auth, asha, "telecaller")
    )
    assert lost.status_code == 404
    held = await client.get(
        f"/api/v1/telecaller/leads/{lead_id}", headers=_staff_headers(bala_auth, bala, "telecaller")
    )
    assert held.status_code == 200, held.text


@pytest.mark.asyncio
async def test_manager_note_and_status_edit_are_lead_updated(client: AsyncClient) -> None:
    token, _, _, team_id, asha, _, _ = await _telecaller_team(client)
    lead_id = await _seed_lead(asha, status="working")
    asha_auth = await _auth_uuid(asha)
    base = f"/api/v1/manager/teams/{team_id}/leads/{lead_id}"

    note = await client.post(
        f"{base}/notes",
        headers=_headers(token),
        json={"body": "Call after lunch.", "follow_up_at": _future()},
    )
    assert note.status_code == 201, note.text
    edited = await client.patch(base, headers=_headers(token), json={"status": "converted"})
    assert edited.status_code == 200, edited.text

    lead_page = f"/dashboard/leads/{lead_id}"
    # Stored rows prove the new enum label exists; neither raises the
    # "new lead assigned" toast that keys on lead_assigned.
    assert await _notices(asha_auth) == [("lead_updated", lead_page), ("lead_updated", lead_page)]


@pytest.mark.asyncio
async def test_manager_task_move_links_the_task_for_both_officers(client: AsyncClient) -> None:
    token, _, manager, _ = await _sub_admin(client)
    _, raiser = await seed_line_staff("telecaller")
    chitra_auth, chitra = await seed_line_staff("employee", first_name="Chitra")
    dev_auth, dev = await seed_line_staff("employee", first_name="Dev")
    team_id = await seed_team(manager, [chitra, dev], member_role="employee")
    task_id, _ = await _seed_task(chitra, raiser, status="in_progress")

    moved = await client.post(
        f"/api/v1/manager/teams/{team_id}/tasks/{task_id}/reassign",
        headers=_headers(token),
        json={"to_staff_profile_uuid": str(dev)},
    )
    assert moved.status_code == 200, moved.text

    task_page = f"/dashboard/tasks/{task_id}"
    assert await _notices(chitra_auth) == [("task_assigned", task_page)]
    assert await _notices(dev_auth) == [("task_assigned", task_page)]

    lost = await client.get(
        f"/api/v1/employee/tasks/{task_id}", headers=_staff_headers(chitra_auth, chitra, "employee")
    )
    assert lost.status_code == 404
    held = await client.get(
        f"/api/v1/employee/tasks/{task_id}", headers=_staff_headers(dev_auth, dev, "employee")
    )
    assert held.status_code == 200, held.text
