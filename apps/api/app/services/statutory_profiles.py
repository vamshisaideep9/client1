"""Staff statutory details for payroll and payslips (client feedback round 4, slice 8).

Owner-session finance service. The route checks the caller's live Account
Manager payroll grant for the department (or platform Admin); this module limits
the target to that department's payroll roster and refuses the caller's own
record, like the payslip designation.

PAN handling
------------
* Encrypted at rest with ``app.core.field_crypto`` (AES-256-GCM under
  ``PAYOUT_DETAILS_ENCRYPTION_KEY``, the payment-destination key), with
  associated data binding the ciphertext to this staff profile and a fresh
  version, so a blob copied to another row fails authentication.
* Write-only: no API response, audit entry or log line carries the full value.
  Every read returns only the masked ``ABCDE****F`` form stored beside it, so no
  read path decrypts.
* Without a configured key outside development, a request that sets a PAN answers
  503 and changes nothing; the other fields can be saved without a PAN.

Gender reuses ``auth_users.gender``. Staff cannot edit their own profile
(CS-021), so the payroll editor sets it for payroll staff in its department.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.core import field_crypto
from app.core.deps import CurrentUser
from app.models.audit_log import AuditAction
from app.models.profile import StaffProfile
from app.models.statutory_profile import StaffStatutoryProfile
from app.models.user import User
from app.schemas.payroll_components import StatutoryProfileInput, StatutoryProfileRead
from app.services.audit_log import record

GENDER_LABELS = {
    "female": "Female",
    "male": "Male",
    "non_binary": "Non-binary",
    "prefer_not_to_say": "Prefer not to say",
}
PROFILE_FIELDS = ("uan", "pf_number", "date_of_birth", "work_location", "aadhaar_last_four")


def mask_pan(pan: str) -> str:
    """ABCDE1234F -> ABCDE****F."""
    return f"{pan[:5]}****{pan[-1]}"


def pan_associated_data(staff_id: UUID, version: UUID) -> bytes:
    return f"statutory-pan:{staff_id}:{version}".encode()


def gender_label(user: User | None) -> str:
    if user is None or not user.gender:
        return ""
    if user.gender == "self_described":
        return user.gender_self_description or ""
    return GENDER_LABELS.get(user.gender, "")


def _name(user: User) -> str:
    return " ".join(part for part in (user.first_name, user.last_name) if part).strip()


def read_model(
    staff: StaffProfile, user: User, row: StaffStatutoryProfile | None
) -> StatutoryProfileRead:
    return StatutoryProfileRead(
        staff_id=staff.id,
        name=_name(user),
        staff_code=staff.staff_code,
        pan_masked=row.pan_masked if row else None,
        aadhaar_last_four=row.aadhaar_last_four if row else None,
        uan=row.uan if row else None,
        pf_number=row.pf_number if row else None,
        date_of_birth=row.date_of_birth if row else None,
        gender=user.gender,
        gender_label=gender_label(user),
        work_location=row.work_location if row else None,
        updated_at=row.updated_at if row else None,
        pan_encryption_available=field_crypto.is_available(),
    )


async def _member(db, line: str, staff_id: UUID, *, lock: bool = False):
    from app.services.payment_setup import roster

    stmt = roster(line).where(StaffProfile.id == staff_id).limit(1)
    if lock:
        stmt = stmt.with_for_update(of=StaffProfile)
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(404, "Employee unavailable in this department.")
    return row[0], row[1]


async def for_staff(db, line: str, staff_id: UUID) -> StatutoryProfileRead:
    staff, user = await _member(db, line, staff_id)
    return read_model(staff, user, await db.get(StaffStatutoryProfile, staff.id))


async def own(db, actor: CurrentUser) -> StatutoryProfileRead:
    row = (
        await db.execute(
            select(StaffProfile, User)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .where(
                StaffProfile.id == actor.staff_profile_uuid,
                StaffProfile.auth_user_uuid == actor.id,
            )
        )
    ).first()
    if not row:
        raise HTTPException(404, "No staff profile.")
    staff, user = row
    return read_model(staff, user, await db.get(StaffStatutoryProfile, staff.id))


async def update(
    db, actor: CurrentUser, line: str, staff_id: UUID, data: StatutoryProfileInput
) -> StatutoryProfileRead:
    staff, user = await _member(db, line, staff_id, lock=True)
    if user.id == actor.id:
        raise HTTPException(403, "Someone else must set your statutory details.")
    supplied = data.model_fields_set
    row = await db.get(StaffStatutoryProfile, staff.id, with_for_update=True)
    created = row is None
    if created:
        row = StaffStatutoryProfile(staff_profile_uuid=staff.id, updated_by=actor.id)
    changed: list[str] = []
    if "pan" in supplied:
        if data.pan is None:
            if row.pan_masked is not None:
                row.pan_encrypted = row.pan_masked = row.pan_version = None
                changed.append("pan")
        else:
            if not field_crypto.is_available():
                raise HTTPException(503, "PAN encryption is unavailable.")
            version = uuid4()
            row.pan_encrypted = field_crypto.encrypt(
                data.pan, associated_data=pan_associated_data(staff.id, version)
            )
            row.pan_masked = mask_pan(data.pan)
            row.pan_version = version
            changed.append("pan")
    for field in PROFILE_FIELDS:
        if field in supplied and getattr(row, field) != getattr(data, field):
            setattr(row, field, getattr(data, field))
            changed.append(field)
    profile_changed = bool(changed)
    if "gender" in supplied and user.gender != data.gender:
        user.gender = data.gender
        user.gender_self_description = None
        changed.append("gender")
    if not changed:
        return read_model(staff, user, None if created else row)
    if profile_changed:
        row.updated_by = actor.id
        row.updated_at = datetime.now(UTC)
        if created:
            db.add(row)
    await db.flush()
    await record(
        db,
        action=AuditAction.STAFF_STATUTORY_UPDATED,
        entity_type="staff_profile",
        entity_uuid=staff.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=line,
        # Field names only: never a PAN, UAN, PF number, birth date or location.
        detail={"fields": sorted(changed)},
    )
    current = await db.get(StaffStatutoryProfile, staff.id)
    return read_model(staff, user, current)


async def payslip_details(db, actor: CurrentUser) -> dict:
    """Statutory fields for the caller's own payslips (masked PAN only)."""
    row = (
        await db.execute(
            select(User, StaffStatutoryProfile)
            .join(StaffProfile, StaffProfile.auth_user_uuid == User.id)
            .outerjoin(
                StaffStatutoryProfile,
                StaffStatutoryProfile.staff_profile_uuid == StaffProfile.id,
            )
            .where(User.id == actor.id, StaffProfile.id == actor.staff_profile_uuid)
        )
    ).first()
    if not row:
        return {}
    user, profile = row
    return {
        "gender": gender_label(user),
        "date_of_birth": profile.date_of_birth if profile else None,
        "work_location": (profile.work_location if profile else None) or "",
        "pan_masked": (profile.pan_masked if profile else None) or "",
        "uan": (profile.uan if profile else None) or "",
        "pf_number": (profile.pf_number if profile else None) or "",
    }
