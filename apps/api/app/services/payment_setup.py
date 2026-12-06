from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.core import field_crypto
from app.models.attendance import AttendanceEmployment
from app.models.audit_log import AuditAction
from app.models.payment_run import (
    PaymentDestination,
    PaymentRun,
    PaymentRunItem,
    PayrollOpeningBalance,
    SalaryStructure,
)
from app.models.profile import AgentProfile, ClientProfile, StaffProfile, SubAdminAccessProfile
from app.models.user import User
from app.schemas.payment_runs import BeneficiaryRead, FinancePerson
from app.services.audit_log import record
from app.services.payment_candidates import PAYROLL_ROLES
from app.services.payments import _mask_destination
from app.services.sub_admin_access import read_access


async def managers(db, line, payroll):
    rows = (
        await db.execute(
            select(StaffProfile, User, SubAdminAccessProfile)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .join(
                SubAdminAccessProfile, SubAdminAccessProfile.staff_profile_uuid == StaffProfile.id
            )
            .where(
                StaffProfile.role == "sub_admin",
                StaffProfile.status == "active",
                User.status == "active",
            )
        )
    ).all()
    result = []
    for _staff, user, profile in rows:
        access = read_access(profile)
        if line in access.lines_for("account_manager", "prepare") and (
            not payroll or line in access.lines_for("account_manager", "payroll")
        ):
            result.append(
                FinancePerson(id=user.id, name=f"{user.first_name} {user.last_name}".strip())
            )
    return result


def roster(line):
    return (
        select(StaffProfile, User)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .join(AttendanceEmployment, AttendanceEmployment.staff_profile_id == StaffProfile.id)
        .where(
            AttendanceEmployment.business_line == line,
            StaffProfile.role.in_(PAYROLL_ROLES),
        )
        .order_by(User.first_name, User.last_name, StaffProfile.staff_code)
    )


async def set_designation(db, actor, line, staff_id, designation):
    row = (
        await db.execute(
            roster(line).where(StaffProfile.id == staff_id).with_for_update(of=StaffProfile)
        )
    ).first()
    if not row:
        raise HTTPException(404, "Employee unavailable in this department.")
    staff, user = row
    if user.id == actor.id:
        raise HTTPException(403, "Someone else must set your designation.")
    before = staff.designation
    if before == designation:
        return
    staff.designation = designation
    await record(
        db,
        action=AuditAction.STAFF_DESIGNATION_UPDATED,
        entity_type="staff_profile",
        entity_uuid=staff.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=line,
        detail={"before": before, "after": designation},
    )


async def add_salary(db, actor, line, data):
    row = (await db.execute(roster(line).where(StaffProfile.id == data.staff_id))).first()
    if not row:
        raise HTTPException(404, "Employee unavailable in this department.")
    if row[1].id == actor.id:
        raise HTTPException(403, "Someone else must enter your salary.")
    created = await db.scalar(
        insert(SalaryStructure)
        .values(
            staff_id=data.staff_id,
            effective_from=data.effective_from,
            business_line=line,
            components=data.components,
            entered_by=actor.id,
            provident_fund_paise=data.provident_fund_paise,
            gratuity_paise=data.gratuity_paise,
            professional_tax_paise=data.professional_tax_paise,
            tds_bps=data.tds_bps,
            esi_paise=data.esi_paise,
            esi_bps=data.esi_bps,
            gst_bps=data.gst_bps,
        )
        .on_conflict_do_nothing()
        .returning(SalaryStructure.staff_id)
    )
    if data.opening_earnings is not None or data.opening_deductions is not None:
        fiscal_year = data.effective_from.year - int(data.effective_from.month < 4)
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": f"payroll-ytd:{row[1].id}:{fiscal_year}"},
        )
        from datetime import date

        if await db.scalar(
            select(PaymentRunItem.id)
            .join(PaymentRun)
            .where(
                PaymentRunItem.user_id == row[1].id,
                PaymentRun.category == "salary",
                PaymentRun.state == "approved",
                PaymentRun.month.between(date(fiscal_year, 4, 1), date(fiscal_year + 1, 3, 31)),
            )
            .limit(1)
        ):
            raise HTTPException(
                409, "Opening balances must precede the first approved payroll of the fiscal year."
            )
        added = await db.scalar(
            insert(PayrollOpeningBalance)
            .values(
                staff_id=data.staff_id,
                fiscal_year=fiscal_year,
                earnings=data.opening_earnings or 0,
                deductions=data.opening_deductions or 0,
                effective_from=data.effective_from,
                entered_by=actor.id,
            )
            .on_conflict_do_nothing()
            .returning(PayrollOpeningBalance.staff_id)
        )
        if not added:
            raise HTTPException(
                409, "Opening balances have already been recorded for this fiscal year."
            )
    if not created:
        raise HTTPException(409, "A salary structure already exists for that effective date.")


async def save_destination(db, actor, line, data):
    profiles = [
        (AgentProfile, actor.agent_profile_uuid),
        (StaffProfile, actor.staff_profile_uuid),
    ]
    # A registered client may own a separate profile for each department.
    eligible = actor.role == "client" and bool(
        await db.scalar(
            select(ClientProfile.id).where(
                ClientProfile.auth_user_uuid == actor.id,
                ClientProfile.business_line.in_((line, "both")),
                ClientProfile.status == "active",
            )
        )
    )
    for model, profile_id in profiles:
        if profile_id and await db.scalar(
            select(model.id).where(
                model.id == profile_id,
                model.auth_user_uuid == actor.id,
                model.business_line.in_((line, "both")),
                model.status == "active",
            )
        ):
            eligible = True
            break
    if not eligible and actor.staff_profile_uuid:
        # Platform-scoped Sub Admins are paid in the department of their payroll enrollment.
        eligible = bool(
            await db.scalar(
                select(StaffProfile.id)
                .join(
                    AttendanceEmployment,
                    AttendanceEmployment.staff_profile_id == StaffProfile.id,
                )
                .where(
                    StaffProfile.id == actor.staff_profile_uuid,
                    StaffProfile.auth_user_uuid == actor.id,
                    StaffProfile.role.in_(PAYROLL_ROLES),
                    StaffProfile.status == "active",
                    AttendanceEmployment.business_line == line,
                )
            )
        )
    if not eligible:
        raise HTTPException(403, "Choose a department on your active profile.")
    if not field_crypto.is_available():
        raise HTTPException(503, "Payment destination encryption is unavailable.")
    version = uuid4()
    raw = data.destination.model_dump()
    values = dict(
        version=version,
        method=data.method.value,
        encrypted=field_crypto.encrypt(
            data.destination.model_dump_json(),
            associated_data=f"finance:{actor.id}:{line}:{version}".encode(),
        ),
        hint=_mask_destination(data.method, raw),
        verified_by=None,
        updated_at=datetime.now(UTC),
    )
    await db.execute(
        insert(PaymentDestination)
        .values(user_id=actor.id, business_line=line, **values)
        .on_conflict_do_update(index_elements=["user_id", "business_line"], set_=values)
    )


async def beneficiaries(db, line, user_id=None):
    stmt = (
        select(PaymentDestination, User)
        .join(User, User.id == PaymentDestination.user_id)
        .where(PaymentDestination.business_line == line)
    )
    if user_id:
        stmt = stmt.where(PaymentDestination.user_id == user_id)
    return [
        BeneficiaryRead(
            id=user.id,
            name=f"{user.first_name} {user.last_name}".strip(),
            version=d.version,
            hint=d.hint,
            method=d.method,
            verified=d.verified_by is not None,
        )
        for d, user in (await db.execute(stmt.order_by(User.first_name, User.id))).all()
    ]


async def verify_destination(db, actor, line, user_id, version, confirmation):
    row = await db.get(PaymentDestination, (user_id, line), with_for_update=True)
    if not row or row.version != version:
        raise HTTPException(409, "Destination changed. Verify the latest details.")
    if user_id == actor.id:
        raise HTTPException(403, "A different finance user must verify this destination.")
    import json

    expected = json.loads(
        field_crypto.decrypt(
            row.encrypted, associated_data=f"finance:{user_id}:{line}:{version}".encode()
        )
    )
    fields = {"bank_account": ("account_number", "ifsc"), "vpa": ("vpa",), "cheque": ()}[row.method]
    if confirmation.method != row.method or any(
        expected[k] != getattr(confirmation.destination, k) for k in fields
    ):
        raise HTTPException(422, "Payment details do not match the submitted destination.")
    row.verified_by = actor.id
