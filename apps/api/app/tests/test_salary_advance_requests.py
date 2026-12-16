"""Round 5 item 1: staff salary advance requests on PostgreSQL. Fictional data only.

``audit_log.actor_uuid`` references ``auth_users``: every audit-writing call runs
as a seeded account. The service clock (``now_ist``) is pinned to a historical
month no other suite uses, so payroll months and locks never collide on a
reused test database.
"""

import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import select, update

from app.db import session as database
from app.models.audit_log import AuditAction, AuditLog
from app.models.notification import Notification
from app.models.payment_run import PaymentRun, SalaryStructure
from app.models.profile import StaffRole
from app.models.salary_advance import SalaryAdvance
from app.models.salary_advance_request import SalaryAdvanceRequest
from app.schemas.salary_advance_requests import AdvanceRequestDecision
from app.services import notification_links as links
from app.services import salary_advance_requests as advance_requests
from app.services import salary_advances
from app.tests.contest_support import as_role, headers, seed_staff
from app.tests.payroll_support import attendance_policy, close_month, enroll, person, unique_month
from app.tests.test_payment_runs import actor
from app.tests.test_payroll_components_db import (
    account_manager,
    approve,
    draft_candidate,
    employ_through,
    staff_token,
)

FINANCE = "/api/v1/finance"
IST = timezone(timedelta(hours=5, minutes=30))
# Monthly gross 25,000.00 rupees: the advance limit.
STRUCTURE = {"Basic": 2_000_000, "house_rent_allowance": 500_000}
GROSS = 2_500_000
QUEUE_LINK = "/dashboard/payment-runs?line=loans&area=salary#advance-requests"
MY_PAY_LINK = "/dashboard/my-pay#advance-requests"


def pin(monkeypatch, month: date) -> datetime:
    moment = datetime(month.year, month.month, 15, 12, 0, tzinfo=IST)
    monkeypatch.setattr(advance_requests, "now_ist", lambda: moment)
    return moment


def add_months(month: date, count: int) -> date:
    return salary_advances.add_months(month, count)


async def notifications(user_id: UUID, title: str) -> list[Notification]:
    async with database.AsyncSessionLocal() as db:
        return list(
            await db.scalars(
                select(Notification).where(
                    Notification.user_uuid == user_id, Notification.title == title
                )
            )
        )


async def audits(entity_id: UUID) -> list[AuditLog]:
    async with database.AsyncSessionLocal() as db:
        return list(
            await db.scalars(
                select(AuditLog)
                .where(AuditLog.entity_uuid == entity_id)
                .order_by(AuditLog.created_at)
            )
        )


def test_installment_is_the_ceiling_and_links_stay_internal() -> None:
    assert advance_requests.installment_for(1_000_000, 3) == 333_334
    assert advance_requests.installment_for(1_200_000, 12) == 100_000
    assert advance_requests.installment_for(1, 12) == 1
    for amount, months in ((0, 3), (100, 0), (100, 13)):
        with pytest.raises(ValueError):
            advance_requests.installment_for(amount, months)
    assert links.advance_request_queue_href("loans") == QUEUE_LINK
    assert links.advance_request_queue_href("both") == "/dashboard/payment-runs"
    assert links.my_advance_requests_href() == MY_PAY_LINK


@pytest.mark.asyncio
async def test_eligibility_limit_one_open_item_and_cancel(client, monkeypatch):
    month = unique_month(base=1400, month=5)
    pin(monkeypatch, month)
    policy = await attendance_policy(month)
    checker = await actor(StaffRole.ADMIN)
    manager, manager_token = await account_manager("loans")
    tele = await enroll(
        StaffRole.TELECALLER, month, policy, checker, entered_by=checker, components=STRUCTURE
    )
    # A raise that starts next month does not count yet.
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            SalaryStructure(
                staff_id=tele.staff_profile_uuid,
                effective_from=add_months(month, 1),
                business_line="loans",
                components={"Basic": 9_000_000},
                entered_by=checker.id,
            )
        )
    user, staff = await seed_staff(StaffRole.EMPLOYEE, business_line="loans")
    unpaid = person(user, staff)
    tele_token, unpaid_token = staff_token(tele), staff_token(unpaid)
    url = f"{FINANCE}/me/advance-requests"
    body = {"amount_paise": 1_000_000, "months": 3, "reason": "Synthetic family expense"}

    eligible = await client.get(url + "/eligibility", headers=headers(tele_token))
    assert eligible.status_code == 200, eligible.text
    assert eligible.json() == {
        "eligible": True,
        "blocked_reason": None,
        "message": "",
        "business_line": "loans",
        "limit_paise": GROSS,
        "max_months": 12,
        "paid_month": month.isoformat(),
        "recovery_start_month": add_months(month, 1).isoformat(),
    }

    # No salary structure: no advance.
    blocked = (await client.get(url + "/eligibility", headers=headers(unpaid_token))).json()
    assert (blocked["eligible"], blocked["blocked_reason"], blocked["limit_paise"]) == (
        False,
        "no_salary",
        0,
    )
    refused = await client.post(url, json=body, headers=headers(unpaid_token))
    assert refused.status_code == 409 and "salary is not set up" in refused.text

    # Over one month's pay is located at the amount; months and reason are bounded.
    over = await client.post(
        url, json={**body, "amount_paise": GROSS + 1}, headers=headers(tele_token)
    )
    assert over.status_code == 422, over.text
    assert [issue["loc"] for issue in over.json()["detail"]] == [["body", "amount_paise"]]
    for bad in ({"months": 0}, {"months": 13}, {"reason": "   "}, {"amount_paise": 0}):
        invalid = await client.post(url, json={**body, **bad}, headers=headers(tele_token))
        assert invalid.status_code == 422, (bad, invalid.text)

    # Two requests at once: the per-person lock lets exactly one through.
    racing = await asyncio.gather(
        *(client.post(url, json=body, headers=headers(tele_token)) for _ in range(2))
    )
    assert sorted(r.status_code for r in racing) == [201, 409], [r.text for r in racing]
    (created,) = [r for r in racing if r.status_code == 201]
    request = created.json()
    assert (
        request["status"],
        request["amount_paise"],
        request["months"],
        request["installment_paise"],
        request["installments"],
        request["limit_paise"],
        request["business_line"],
        request["mine"],
    ) == ("pending", 1_000_000, 3, 333_334, 3, GROSS, "loans", True)
    request_id = UUID(request["id"])

    # One open request at a time.
    again = await client.post(url, json=body, headers=headers(tele_token))
    assert again.status_code == 409 and "waiting for a decision" in again.text
    pending = (await client.get(url + "/eligibility", headers=headers(tele_token))).json()
    assert pending["blocked_reason"] == "pending_request" and not pending["eligible"]

    # The department's Account Manager hears about it with a link to their queue.
    (heard,) = await notifications(manager.id, "Salary advance request")
    assert heard.href == QUEUE_LINK
    assert "1,000,000" not in heard.body and "Synthetic family" not in heard.body

    # Only the requester withdraws, only while pending.
    cancel_url = f"{url}/{request_id}/cancel"
    for token in (unpaid_token, manager_token):
        assert (await client.post(cancel_url, headers=headers(token))).status_code == 404
    withdrawn = await client.post(cancel_url, headers=headers(tele_token))
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "cancelled"
    assert withdrawn.json()["cancelled_at"]
    assert (await client.post(cancel_url, headers=headers(tele_token))).status_code == 409

    mine = (await client.get(url, headers=headers(tele_token))).json()
    assert [(r["id"], r["status"]) for r in mine] == [(str(request_id), "cancelled")]
    assert (await client.get(url, headers=headers(unpaid_token))).json() == []
    assert [(a.action, a.actor_uuid) for a in await audits(request_id)] == [
        (AuditAction.SALARY_ADVANCE_REQUESTED, tele.id),
        (AuditAction.SALARY_ADVANCE_REQUEST_CANCELLED, tele.id),
    ]

    # An advance still being recovered blocks a new request.
    async with database.AsyncSessionLocal() as db, db.begin():
        recorded = SalaryAdvance(
            staff_profile_uuid=tele.staff_profile_uuid,
            business_line="loans",
            amount_paise=100_000,
            paid_month=month,
            recovery_start_month=add_months(month, 1),
            installment_paise=100_000,
            outstanding_paise=100_000,
            status="scheduled",
            note="Synthetic earlier advance",
            created_by=manager.id,
        )
        db.add(recorded)
    owed = (await client.get(url + "/eligibility", headers=headers(tele_token))).json()
    assert owed["blocked_reason"] == "unrecovered_advance"
    blocked_by_advance = await client.post(url, json=body, headers=headers(tele_token))
    assert blocked_by_advance.status_code == 409 and "still being repaid" in blocked_by_advance.text
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(SalaryAdvance)
            .where(SalaryAdvance.id == recorded.id)
            .values(
                status="cancelled",
                cancelled_by=manager.id,
                cancelled_at=datetime.now(IST),
                cancel_note="Synthetic cleanup",
            )
        )
    assert (await client.get(url + "/eligibility", headers=headers(tele_token))).json()["eligible"]

    # The request role has no direct access to the table.
    with pytest.raises(Exception, match="permission denied"):
        await as_role(
            "SELECT id FROM salary_advance_requests",
            user_uuid=tele.id,
            role="telecaller",
            platform_scope="false",
            staff_profile_uuid=tele.staff_profile_uuid,
        )


@pytest.mark.asyncio
async def test_account_manager_approves_into_first_open_payroll_and_payroll_recovers(
    client, monkeypatch
):
    month = unique_month(base=1600, month=5)
    pin(monkeypatch, month)
    paid, recovery = add_months(month, 1), add_months(month, 2)
    policy = await attendance_policy(month)
    checker = await actor(StaffRole.ADMIN)
    manager, manager_token = await account_manager("loans")
    second, second_token = await account_manager("loans")
    _, other_line_token = await account_manager("real_estate")
    tele = await enroll(
        StaffRole.TELECALLER, month, policy, checker, entered_by=checker, components=STRUCTURE
    )
    officer = await enroll(
        StaffRole.EMPLOYEE, month, policy, checker, entered_by=checker, components=STRUCTURE
    )
    # The second Account Manager is on the department's payroll too.
    await enroll(
        StaffRole.SUB_ADMIN,
        month,
        policy,
        checker,
        existing=second,
        entered_by=checker,
        components=STRUCTURE,
    )
    # This month's payroll is already submitted, so the advance waits for the next one.
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            PaymentRun(
                category="salary",
                business_line="loans",
                month=month,
                owner_id=manager.id,
                state="submitted",
                history=[],
            )
        )
    tele_token, officer_token = staff_token(tele), staff_token(officer)
    mine_url = f"{FINANCE}/me/advance-requests"
    preview = (await client.get(mine_url + "/eligibility", headers=headers(tele_token))).json()
    assert (preview["paid_month"], preview["recovery_start_month"]) == (
        paid.isoformat(),
        recovery.isoformat(),
    )
    created = await client.post(
        mine_url,
        json={"amount_paise": 1_000_000, "months": 3, "reason": "Synthetic medical bill"},
        headers=headers(tele_token),
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]

    # The queue: the department's Account Managers only.
    queue_url = f"{FINANCE}/advance-requests?line=loans"
    for token in (officer_token, tele_token, other_line_token):
        assert (await client.get(queue_url, headers=headers(token))).status_code == 403
    other_queue = await client.get(
        f"{FINANCE}/advance-requests?line=real_estate", headers=headers(other_line_token)
    )
    assert other_queue.status_code == 200
    assert request_id not in {r["id"] for r in other_queue.json()}
    listed = await client.get(queue_url + "&status=pending", headers=headers(manager_token))
    assert listed.status_code == 200, listed.text
    (row,) = [r for r in listed.json() if r["id"] == request_id]
    assert (row["name"].split()[0], row["limit_paise"], row["limit_now_paise"]) == (
        "Staff",
        GROSS,
        GROSS,
    )
    assert (row["installment_paise"], row["reason"], row["mine"]) == (
        333_334,
        "Synthetic medical bill",
        False,
    )

    # The second Account Manager's own request: they cannot decide it.
    own = await client.post(
        mine_url,
        json={"amount_paise": 500_000, "months": 2, "reason": "Synthetic own advance"},
        headers=headers(second_token),
    )
    assert own.status_code == 201, own.text
    own_id = own.json()["id"]
    # Account Managers hear about it, but never about their own request.
    assert len(await notifications(second.id, "Salary advance request")) == 1
    decision_url = f"{FINANCE}/advance-requests/{{}}/decision"
    self_decided = await client.post(
        decision_url.format(own_id), json={"approve": True}, headers=headers(second_token)
    )
    assert self_decided.status_code == 403, self_decided.text
    assert "own advance request" in self_decided.text

    # A non-finance user and another department's Account Manager cannot decide.
    for token in (officer_token, tele_token, other_line_token):
        denied = await client.post(
            decision_url.format(request_id), json={"approve": True}, headers=headers(token)
        )
        assert denied.status_code == 403, denied.text
    # A rejection needs a note.
    no_note = await client.post(
        decision_url.format(request_id),
        json={"approve": False, "note": "  "},
        headers=headers(manager_token),
    )
    assert no_note.status_code == 422
    assert [issue["loc"] for issue in no_note.json()["detail"]] == [["body", "note"]]

    approved = await client.post(
        decision_url.format(request_id),
        json={"approve": True, "note": "Synthetic approval"},
        headers=headers(manager_token),
    )
    assert approved.status_code == 200, approved.text
    decided = approved.json()
    assert (decided["status"], decided["paid_month"], decided["recovery_start_month"]) == (
        "approved",
        paid.isoformat(),
        recovery.isoformat(),
    )
    assert decided["decision_note"] == "Synthetic approval" and decided["decided_by_name"]
    advance_id = decided["advance_id"]
    twice = await client.post(
        decision_url.format(request_id), json={"approve": True}, headers=headers(manager_token)
    )
    assert twice.status_code == 409

    async with database.AsyncSessionLocal() as db:
        advance = await db.get(SalaryAdvance, UUID(advance_id))
        stored = await db.get(SalaryAdvanceRequest, UUID(request_id))
    assert (
        advance.status,
        advance.amount_paise,
        advance.outstanding_paise,
        advance.installment_paise,
        advance.paid_month,
        advance.recovery_start_month,
        advance.note,
        advance.created_by,
    ) == (
        "scheduled",
        1_000_000,
        1_000_000,
        333_334,
        paid,
        recovery,
        "Synthetic medical bill",
        manager.id,
    )
    assert (stored.decided_by, stored.advance_id) == (manager.id, advance.id)
    assert [(a.action, a.actor_uuid) for a in await audits(UUID(request_id))] == [
        (AuditAction.SALARY_ADVANCE_REQUESTED, tele.id),
        (AuditAction.SALARY_ADVANCE_REQUEST_APPROVED, manager.id),
    ]
    (created_audit,) = await audits(advance.id)
    assert created_audit.action == AuditAction.SALARY_ADVANCE_CREATED
    assert created_audit.detail["request_id"] == request_id
    (told,) = await notifications(tele.id, "Salary advance approved")
    assert told.href == MY_PAY_LINK
    # With an advance being repaid, the person cannot ask again.
    after = (await client.get(mine_url + "/eligibility", headers=headers(tele_token))).json()
    assert after["blocked_reason"] == "unrecovered_advance"

    # An Admin decides the second Account Manager's request (a rejection with a note).
    async with database.AsyncSessionLocal() as db, db.begin():
        rejected = await advance_requests.decide(
            db,
            checker,
            UUID(own_id),
            AdvanceRequestDecision(approve=False, note="Synthetic: not this month"),
            BackgroundTasks(),
        )
    assert (rejected.status, rejected.decision_note, rejected.advance_id) == (
        "rejected",
        "Synthetic: not this month",
        None,
    )
    with pytest.raises(HTTPException) as late:
        async with database.AsyncSessionLocal() as db, db.begin():
            await advance_requests.decide(
                db, manager, UUID(own_id), AdvanceRequestDecision(approve=True), BackgroundTasks()
            )
    assert late.value.status_code == 409
    second_mine = (await client.get(mine_url, headers=headers(second_token))).json()
    assert [(r["status"], r["decision_note"]) for r in second_mine] == [
        ("rejected", "Synthetic: not this month")
    ]
    assert (await client.get(mine_url + "/eligibility", headers=headers(second_token))).json()[
        "eligible"
    ]

    # Payroll pays the advance in the first open month and recovers the
    # installment from the next, through the existing payroll path.
    await employ_through(tele, recovery, policy)
    await close_month(paid)
    item, _ = await draft_candidate(manager, paid, tele.id)
    assert item.advances == {advance_id: 1_000_000} and item.recoveries == {}
    await approve(manager, checker, paid, item.key)
    async with database.AsyncSessionLocal() as db:
        assert (await db.get(SalaryAdvance, UUID(advance_id))).status == "recovering"
    await close_month(recovery)
    due, _ = await draft_candidate(manager, recovery, tele.id)
    assert due.advances == {}
    assert due.recoveries == {advance_id: 333_334}
    assert due.deductions["advance_recovery"] == 333_334
