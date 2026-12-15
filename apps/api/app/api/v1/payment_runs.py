"""Finance API. Live finance grants are validated within the write transaction."""

from collections.abc import AsyncIterator
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.brand import branded_filename
from app.core.deps import CurrentUser, get_personal_user
from app.db import session as database
from app.models.payment_run import PaymentRun
from app.schemas.earnings_statements import EarningsStatement, StatementPeriod, StatementPerson
from app.schemas.pay_documents import PayDocument
from app.schemas.payment_runs import (
    BeneficiaryInput,
    BeneficiaryRead,
    Candidate,
    DesignationInput,
    FinancePerson,
    GstRateInput,
    GstRateRead,
    PayrollEmployee,
    RunAction,
    RunDetail,
    RunPeriod,
    RunSelection,
    RunSummary,
    SalaryInput,
    TdsCategory,
    TdsCategoryRate,
    TdsOverrideInput,
    TdsOverrideRead,
    TdsRateInput,
    TdsSettings,
)
from app.schemas.payroll_components import (
    AdvanceStatus,
    AttendanceBreakdown,
    SalaryAdvanceCancel,
    SalaryAdvanceInput,
    SalaryAdvanceRead,
    StatutoryProfileInput,
    StatutoryProfileRead,
)
from app.schemas.payroll_requests import PayrollRequestDecision, PayrollRequestRead, RequestStatus
from app.schemas.salary_advance_requests import (
    AdvanceEligibility,
    AdvanceRequestDecision,
    AdvanceRequestInput,
    AdvanceRequestRead,
    AdvanceRequestStatus,
)
from app.schemas.staff_information import MyHierarchy, MyStaffProfile, StaffPersonalDetails
from app.schemas.sub_admin_access import AccessLine
from app.services import (
    attendance_breakdown,
    payments,
    payroll_requests,
    salary_advances,
    statutory_profiles,
    tds,
)
from app.services import earnings_statements as statements
from app.services import payment_runs as runs
from app.services import payment_setup as setup
from app.services import salary_advance_requests as advance_requests
from app.services.finance_access import finance_access
from app.services.pay_documents import personal_documents
from app.services.payment_candidates import candidates
from app.services.staff_information import my_hierarchy, my_staff_profile

router = APIRouter()


async def session(response: Response) -> AsyncIterator[AsyncSession]:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        async with database.AsyncSessionLocal() as db, db.begin():
            yield db
    except IntegrityError:
        raise HTTPException(
            409, "A concurrent change affected this payment. Refresh and review."
        ) from None
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) in {"40001", "40P01"}:
            raise HTTPException(409, "Concurrent update. Refresh and review the run.") from None
        raise
    except payments.PayoutError as exc:
        raise HTTPException(409, str(exc)) from None


DB = Depends(session, scope="function")
USER = Depends(get_personal_user)


@router.get("/me/profile", response_model=MyStaffProfile)
async def read_my_profile(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await my_staff_profile(db, actor)


@router.put("/me/profile", response_model=MyStaffProfile)
async def save_my_profile(
    data: StaffPersonalDetails, actor: CurrentUser = USER, db: AsyncSession = DB
):
    return await my_staff_profile(db, actor, data)


@router.get("/me/hierarchy", response_model=MyHierarchy)
async def read_my_hierarchy(actor: CurrentUser = USER, db: AsyncSession = DB):
    """The caller's own reporting chain and direct reports; takes no lookup input."""
    return await my_hierarchy(db, actor)


@router.get("/me/documents", response_model=list[PayDocument])
async def documents(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await personal_documents(db, actor)


@router.get("/runs", response_model=list[RunSummary])
async def list_runs(
    line: AccessLine, payroll: bool = False, actor: CurrentUser = USER, db: AsyncSession = DB
):
    await finance_access(db, actor, line, payroll=payroll)
    category = (PaymentRun.category == "salary") if payroll else (PaymentRun.category != "salary")
    rows = await db.scalars(
        select(PaymentRun)
        .where(PaymentRun.business_line == line, category)
        .order_by(PaymentRun.updated_at.desc())
        .limit(200)
    )
    return [await runs.summary(db, r, actor) for r in rows]


@router.post("/runs", response_model=RunDetail)
async def claim_run(data: RunPeriod, actor: CurrentUser = USER, db: AsyncSession = DB):
    return await runs.claim(db, actor, data)


@router.get("/runs/{run_id}", response_model=RunDetail)
async def read_run(run_id: UUID, actor: CurrentUser = USER, db: AsyncSession = DB):
    return await runs.detail(db, await runs.locked(db, run_id, actor), actor)


@router.get("/runs/{run_id}/eligible", response_model=list[Candidate])
async def eligibility(run_id: UUID, actor: CurrentUser = USER, db: AsyncSession = DB):
    run = await runs.locked(db, run_id, actor, prepare=True)
    runs.require_owner(run, actor)
    return await candidates(db, run)


@router.put("/runs/{run_id}/items", response_model=RunDetail)
async def edit_run(
    run_id: UUID, data: RunSelection, actor: CurrentUser = USER, db: AsyncSession = DB
):
    return await runs.save(db, await runs.locked(db, run_id, actor, prepare=True), actor, data)


@router.post("/runs/{run_id}/actions/{action}", response_model=RunDetail)
async def act(
    run_id: UUID,
    action: Literal["submit", "return", "approve", "handoff"],
    data: RunAction,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    run = await runs.locked(db, run_id, actor, prepare=True, admin_only=action != "submit")
    return await runs.change(db, run, actor, action, data)


@router.post("/runs/{run_id}/retry/{payout_id}", response_model=RunDetail)
async def retry(
    run_id: UUID, payout_id: UUID, data: RunAction, actor: CurrentUser = USER, db: AsyncSession = DB
):
    run = await runs.locked(db, run_id, actor, admin_only=True)
    return await runs.retry(db, run, actor, payout_id, data.version)


@router.get("/requests", response_model=list[PayrollRequestRead])
async def payroll_requests_inbox(
    line: AccessLine,
    month: date,
    status: RequestStatus | None = None,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    """Team Manager amount requests for one department and pay month (CS-033)."""
    await finance_access(db, actor, line, payroll=True)
    return await payroll_requests.inbox(db, actor, line, month, status)


@router.post("/requests/{request_id}/decision", response_model=PayrollRequestRead)
async def decide_payroll_request(
    request_id: UUID,
    data: PayrollRequestDecision,
    tasks: BackgroundTasks,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    return await payroll_requests.decide(db, actor, request_id, data, tasks)


@router.get("/tds", response_model=TdsSettings)
async def tds_settings(line: AccessLine, actor: CurrentUser = USER, db: AsyncSession = DB):
    await finance_access(db, actor, line, prepare=True)
    rates, overrides = await tds.settings_for(db, line)
    return TdsSettings(
        rates=[TdsCategoryRate(category=c, rate_bps=r) for c, r in rates.items()],
        overrides=[
            TdsOverrideRead(
                user_id=row.user_id,
                name=name,
                rate_bps=row.rate_bps,
                note=row.note,
                updated_at=row.updated_at,
            )
            for row, name in overrides
        ],
        gst_rates=[
            GstRateRead(
                user_id=row.user_id,
                name=name,
                rate_bps=row.rate_bps,
                note=row.note,
                updated_at=row.updated_at,
            )
            for row, name in await tds.gst_settings_for(db, line)
        ],
    )


@router.put("/tds/rates/{category}", status_code=204)
async def tds_rate(
    category: TdsCategory,
    line: AccessLine,
    data: TdsRateInput,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, prepare=True)
    await tds.set_rate(db, actor, line, category, data.rate_bps)


@router.put("/tds/overrides/{user_id}", status_code=204)
async def tds_override(
    user_id: UUID,
    line: AccessLine,
    data: TdsOverrideInput,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, prepare=True)
    await tds.set_override(db, actor, line, user_id, data.rate_bps, data.note)


@router.put("/gst/{user_id}", status_code=204)
async def gst_rate(
    user_id: UUID,
    line: AccessLine,
    data: GstRateInput,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    """Set or remove an Agent's or Client's GST rate (round 4 slice 10).

    Only payouts authorized afterwards use it; recorded payouts keep their GST.
    """
    await finance_access(db, actor, line, prepare=True)
    await tds.set_gst(db, actor, line, user_id, data.rate_bps, data.note)


# Round 4 slice 10: weekly, monthly and financial-year earnings statements for
# Agents and Clients, from paid payouts and their recorded TDS and GST.


def _csv(doc: EarningsStatement) -> Response:
    return Response(
        content=statements.csv_text(doc).encode(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{branded_filename(statements.csv_filename(doc))}"'
            ),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/me/statement", response_model=EarningsStatement)
async def my_statement(
    period: StatementPeriod,
    start: date,
    line: AccessLine | None = None,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    """Your own statement; omit ``line`` for your first department."""
    subject = await statements.own_subject(db, actor, line)
    return await statements.statement(db, subject, period, start)


@router.get("/me/statement/export", response_class=Response)
async def my_statement_csv(
    period: StatementPeriod,
    start: date,
    line: AccessLine | None = None,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    subject = await statements.own_subject(db, actor, line)
    return _csv(await statements.statement(db, subject, period, start))


@router.get("/statements/people", response_model=list[StatementPerson])
async def statement_people(line: AccessLine, actor: CurrentUser = USER, db: AsyncSession = DB):
    """Agents and Clients with paid payouts in the department (view grant or Admin)."""
    return await statements.people(db, actor, line)


@router.get("/statements/{user_id}", response_model=EarningsStatement)
async def person_statement(
    user_id: UUID,
    period: StatementPeriod,
    start: date,
    line: AccessLine,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    """An Agent's or Client's statement for the department's Account Manager or an Admin."""
    subject = await statements.person_subject(db, actor, user_id, line)
    return await statements.statement(db, subject, period, start)


@router.get("/statements/{user_id}/export", response_class=Response)
async def person_statement_csv(
    user_id: UUID,
    period: StatementPeriod,
    start: date,
    line: AccessLine,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    subject = await statements.person_subject(db, actor, user_id, line)
    return _csv(await statements.statement(db, subject, period, start))


@router.get("/managers", response_model=list[FinancePerson])
async def managers(
    line: AccessLine, payroll: bool = False, actor: CurrentUser = USER, db: AsyncSession = DB
):
    await finance_access(db, actor, line, admin_only=True)
    return await setup.managers(db, line, payroll)


@router.get("/employees", response_model=list[PayrollEmployee])
async def employees(line: AccessLine, actor: CurrentUser = USER, db: AsyncSession = DB):
    await finance_access(db, actor, line, prepare=True, payroll=True)
    return [
        PayrollEmployee(
            id=staff.id,
            name=f"{user.first_name} {user.last_name} · {staff.staff_code}",
            role=str(getattr(staff.role, "value", staff.role)),
            staff_code=staff.staff_code,
            designation=staff.designation,
        )
        for staff, user in (await db.execute(setup.roster(line))).all()
    ]


@router.put("/employees/{staff_id}/designation", status_code=204)
async def designation(
    staff_id: UUID,
    line: AccessLine,
    data: DesignationInput,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, prepare=True, payroll=True)
    await setup.set_designation(db, actor, line, staff_id, data.designation)


@router.post("/salaries", status_code=204)
async def salary(
    line: AccessLine, data: SalaryInput, actor: CurrentUser = USER, db: AsyncSession = DB
):
    await finance_access(db, actor, line, prepare=True, payroll=True)
    await setup.add_salary(db, actor, line, data)


@router.get("/beneficiaries", response_model=list[BeneficiaryRead])
async def beneficiaries(line: AccessLine, actor: CurrentUser = USER, db: AsyncSession = DB):
    await finance_access(db, actor, line, prepare=True)
    return await setup.beneficiaries(db, line)


@router.post("/beneficiaries/{user_id}/verify/{version}", status_code=204)
async def verify(
    user_id: UUID,
    version: UUID,
    line: AccessLine,
    data: BeneficiaryInput,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, prepare=True)
    await setup.verify_destination(db, actor, line, user_id, version, data)


@router.put("/me/destination", status_code=204)
async def save_destination(
    line: AccessLine, data: BeneficiaryInput, actor: CurrentUser = USER, db: AsyncSession = DB
):
    await setup.save_destination(db, actor, line, data)


@router.get("/me/destination", response_model=list[BeneficiaryRead])
async def my_destination(line: AccessLine, actor: CurrentUser = USER, db: AsyncSession = DB):
    return await setup.beneficiaries(db, line, actor.id)


# Round 4 payroll components: salary advances, statutory details and the
# attendance calculation behind the prorated salary.


@router.get("/advances", response_model=list[SalaryAdvanceRead])
async def list_salary_advances(
    line: AccessLine,
    staff_id: UUID | None = None,
    status: AdvanceStatus | None = None,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, payroll=True)
    return await salary_advances.list_for_line(db, line, staff_id, status)


@router.post("/advances", response_model=SalaryAdvanceRead, status_code=201)
async def record_salary_advance(
    line: AccessLine, data: SalaryAdvanceInput, actor: CurrentUser = USER, db: AsyncSession = DB
):
    await finance_access(db, actor, line, prepare=True, payroll=True)
    return await salary_advances.create(db, actor, line, data)


@router.post("/advances/{advance_id}/cancel", response_model=SalaryAdvanceRead)
async def cancel_salary_advance(
    advance_id: UUID, data: SalaryAdvanceCancel, actor: CurrentUser = USER, db: AsyncSession = DB
):
    row = await salary_advances.locked_advance(db, advance_id)
    await finance_access(db, actor, row.business_line, prepare=True, payroll=True)
    return await salary_advances.cancel(db, actor, row, data.note)


@router.get("/me/advances", response_model=list[SalaryAdvanceRead])
async def my_salary_advances(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await salary_advances.list_own(db, actor)


# Round 5 item 1: staff ask for a salary advance; the department's Account
# Manager (or a platform Admin) decides. The service re-reads the caller's live
# staff profile, so these personal routes take no person or department input.


@router.get("/me/advance-requests/eligibility", response_model=AdvanceEligibility)
async def advance_request_eligibility(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await advance_requests.eligibility(db, actor)


@router.get("/me/advance-requests", response_model=list[AdvanceRequestRead])
async def my_advance_requests(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await advance_requests.list_own(db, actor)


@router.post("/me/advance-requests", response_model=AdvanceRequestRead, status_code=201)
async def request_salary_advance(
    data: AdvanceRequestInput,
    tasks: BackgroundTasks,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    return await advance_requests.request(db, actor, data, tasks)


@router.post("/me/advance-requests/{request_id}/cancel", response_model=AdvanceRequestRead)
async def cancel_advance_request(
    request_id: UUID, actor: CurrentUser = USER, db: AsyncSession = DB
):
    return await advance_requests.cancel(db, actor, request_id)


@router.get("/advance-requests", response_model=list[AdvanceRequestRead])
async def list_advance_requests(
    line: AccessLine,
    status: AdvanceRequestStatus | None = None,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, payroll=True)
    return await advance_requests.queue(db, actor, line, status)


@router.post("/advance-requests/{request_id}/decision", response_model=AdvanceRequestRead)
async def decide_advance_request(
    request_id: UUID,
    data: AdvanceRequestDecision,
    tasks: BackgroundTasks,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    return await advance_requests.decide(db, actor, request_id, data, tasks)


@router.get("/employees/{staff_id}/statutory", response_model=StatutoryProfileRead)
async def read_statutory_profile(
    staff_id: UUID, line: AccessLine, actor: CurrentUser = USER, db: AsyncSession = DB
):
    await finance_access(db, actor, line, payroll=True)
    return await statutory_profiles.for_staff(db, line, staff_id)


@router.put("/employees/{staff_id}/statutory", response_model=StatutoryProfileRead)
async def update_statutory_profile(
    staff_id: UUID,
    line: AccessLine,
    data: StatutoryProfileInput,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    await finance_access(db, actor, line, prepare=True, payroll=True)
    return await statutory_profiles.update(db, actor, line, staff_id, data)


@router.get("/me/statutory", response_model=StatutoryProfileRead)
async def my_statutory_profile(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await statutory_profiles.own(db, actor)


@router.get("/attendance-breakdown", response_model=AttendanceBreakdown)
async def payroll_attendance_breakdown(
    month: date,
    line: AccessLine | None = None,
    user_id: UUID | None = None,
    payslip_id: UUID | None = None,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    """Per-day codes, loss of pay and the proration behind a month's salary.

    Omit ``user_id`` for your own month. Another person's month needs the
    department's payroll grant (or platform Admin); otherwise the answer is 404.
    """
    if payslip_id is not None:
        return await attendance_breakdown.issued_breakdown(
            db, actor, line, month, user_id, payslip_id
        )
    return await attendance_breakdown.breakdown(db, actor, line, month, user_id)
