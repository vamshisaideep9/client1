"""Transactional supervision and grant management."""

import json
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select, text, update

from app.core.security import generate_temp_password, hash_password
from app.models.audit_log import AuditAction
from app.models.profile import StaffProfile
from app.models.staff_invite import StaffInviteLink
from app.models.user import User
from app.schemas.admin_hierarchy import Grant, HierarchyRead
from app.services import admin_powers, staff_invites
from app.services.audit_log import record
from app.services.auth_service import _revoke_all_refresh_tokens


async def main_id(db):
    return await db.scalar(select(StaffProfile.id).where(StaffProfile.is_primary_admin))


async def require_main(db, user):
    if await main_id(db) != user.staff_profile_uuid:
        raise HTTPException(403, "Main Admin required.")


async def audit(db, user, target, **details):
    await record(
        db,
        action=AuditAction.ADMIN_SUPERVISION_CHANGED,
        entity_type="staff_profile",
        entity_uuid=target,
        actor_uuid=user.id,
        actor_role=user.role,
        detail=details,
    )


async def overview(db, user):
    root = await main_id(db)
    if root is None:
        raise HTTPException(409, "Main Admin must be provisioned first.")
    main = root == user.staff_profile_uuid
    own = (
        await db.execute(
            text("SELECT grants FROM admin_authorities WHERE staff_id=:id"),
            {"id": user.staff_profile_uuid},
        )
    ).scalar_one_or_none() or []
    admins = []
    if main:
        admins = (
            (
                await db.execute(
                    text("""
            SELECT p.id, concat_ws(' ',u.first_name,u.last_name) AS name,
                   p.status='active' AS active,a.legacy,a.version,a.reviewed,a.grants
            FROM staff_profiles p JOIN auth_users u ON u.id=p.auth_user_uuid
            JOIN admin_authorities a ON a.staff_id=p.id WHERE NOT p.is_primary_admin
            AND u.status <> 'soft_deleted' ORDER BY name,p.id
        """)
                )
            )
            .mappings()
            .all()
        )
    roster = []
    if main or (
        user.admin_grants is not None and any(g.action == "staff.view" for g in user.admin_grants)
    ):
        roster = (
            (
                await db.execute(
                    text("""
            SELECT s.staff_id AS id, concat_ws(' ',u.first_name,u.last_name) AS name,
                   p.staff_code,s.supervisor_id,p.status,coalesce(a.status,'legacy') AS
                access_status,s.version
            FROM sub_admin_supervision s JOIN staff_profiles p ON s.staff_id=p.id
            JOIN auth_users u ON u.id=p.auth_user_uuid LEFT JOIN sub_admin_access a ON
                a.staff_profile_uuid=p.id
            WHERE (:main OR s.supervisor_id=:actor) AND u.status <> 'soft_deleted' ORDER BY
                name,p.id
        """),
                    {"main": main, "actor": user.staff_profile_uuid},
                )
            )
            .mappings()
            .all()
        )
    return HierarchyRead(
        managed=user.admin_grants is not None,
        is_main=main,
        main_id=root,
        admins=admins,
        roster=roster,
        catalogue=admin_powers.catalogue() if main else [],
        powers=own if user.admin_grants is not None else [],
        enforced=await db.scalar(text("SELECT enforced FROM admin_hierarchy_rollout")),
    )


async def writer_lock(db):
    await db.execute(text("select pg_advisory_xact_lock(:key)"), {"key": admin_powers.LOCK})


async def save_grants(db, user, target, body):
    await require_main(db, user)
    grants = sorted(set(body.grants), key=lambda g: (g.action, g.scope))
    if len(grants) != len(body.grants) or any(
        g.scope not in admin_powers.SCOPES.get(g.action, ()) for g in grants
    ):
        raise HTTPException(422, "Choose valid, distinct powers and departments.")
    staff_actions = {g.action for g in grants if g.action.startswith("staff.")}
    if staff_actions - {"staff.view", "staff.create"} and "staff.view" not in staff_actions:
        raise HTTPException(422, "Grant roster viewing before managing existing Sub Admins.")
    await writer_lock(db)
    row = (
        (
            await db.execute(
                text("SELECT version,grants FROM admin_authorities WHERE staff_id=:id FOR UPDATE"),
                {"id": target},
            )
        )
        .mappings()
        .one_or_none()
    )
    if not row or target == user.staff_profile_uuid:
        raise HTTPException(404, "Additional Admin not found.")
    check_version(row.version, body.expected_version)
    values = [g.model_dump() for g in grants]
    await db.execute(
        text(
            "UPDATE admin_authorities SET version=version+1, "
            "reviewed=true,grants=CAST(:grants AS jsonb) WHERE staff_id=:id"
        ),
        {"id": target, "grants": json.dumps(values)},
    )
    await audit(db, user, target, change="grants", previous=row.grants, current=values)
    await db.commit()


def check_version(actual, expected):
    if actual != expected:
        raise HTTPException(409, "This record changed. Refresh and review it again.")


async def enforce(db, user):
    await require_main(db, user)
    await writer_lock(db)
    if await db.scalar(
        text("""SELECT EXISTS(SELECT 1 FROM admin_authorities a
        JOIN staff_profiles p ON p.id=a.staff_id JOIN auth_users u ON u.id=p.auth_user_uuid
        WHERE a.legacy AND NOT p.is_primary_admin AND NOT a.reviewed
        AND u.status <> 'soft_deleted')""")
    ):
        raise HTTPException(409, "Review each existing Admin before activating permissions.")
    if not await db.scalar(text("SELECT enforced FROM admin_hierarchy_rollout")):
        await db.execute(text("UPDATE admin_hierarchy_rollout SET enforced=true"))
        await audit(db, user, user.staff_profile_uuid, change="enforcement_activated")
    await db.commit()


async def target_row(db, user, target, action):
    main = await main_id(db) == user.staff_profile_uuid
    if not main:
        # Legacy Admins also need an explicit grant on new management endpoints.
        if user.admin_grants is None:
            raise HTTPException(403, "Activate reviewed permissions before managing staff.")
        if Grant(action=action, scope="platform") not in user.admin_grants:
            raise HTTPException(403, "Insufficient staff management permissions.")
        await db.execute(
            text("SELECT set_config('app.admin_action',:action,true)"), {"action": action}
        )
    row = (
        (
            await db.execute(
                text("""SELECT s.*,p.auth_user_uuid,p.status,u.status AS account_status
        FROM sub_admin_supervision s JOIN staff_profiles p ON s.staff_id=p.id
        JOIN auth_users u ON u.id=p.auth_user_uuid
        WHERE s.staff_id=:target AND (:main OR s.supervisor_id=:actor)
          AND u.status <> 'soft_deleted' FOR UPDATE OF s,p,u"""),
                {"target": target, "main": main, "actor": user.staff_profile_uuid},
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Sub Admin not found.")
    return row, main


async def revoke_links(db, target):
    await db.execute(
        update(StaffInviteLink)
        .where(
            StaffInviteLink.staff_profile_uuid == target,
            StaffInviteLink.used_at.is_(None),
            StaffInviteLink.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


async def transfer(db, user, target, body):
    await require_main(db, user)
    await writer_lock(db)
    row, _ = await target_row(db, user, target, "staff.view")
    check_version(row.version, body.expected_version)
    manager = await db.get(StaffProfile, body.supervisor_id, with_for_update=True)
    if (
        not manager
        or manager.role != "admin"
        or manager.status != "active"
        or manager.scope != "platform"
        or await db.scalar(select(User.status).where(User.id == manager.auth_user_uuid))
        not in ("active", "pending_password_reset")
    ):
        raise HTTPException(409, "Choose an active Admin.")
    if row.supervisor_id != manager.id:
        await move_report(db, user, target, row, manager.id)
    await db.commit()


async def move_report(db, user, target, row, supervisor_id):
    await db.execute(
        text(
            "UPDATE sub_admin_supervision SET supervisor_id=:new,version=version+1 "
            "WHERE staff_id=:id"
        ),
        {"id": target, "new": supervisor_id},
    )
    await revoke_links(db, target)
    await audit(
        db,
        user,
        target,
        change="transfer",
        previous=str(row.supervisor_id),
        current=str(supervisor_id),
    )
    # The previous supervisor may still know a temporary first-login password.
    account = await db.get(User, row.auth_user_uuid, with_for_update=True, populate_existing=True)
    if account.status == "pending_password_reset":
        account.password_hash = await hash_password(generate_temp_password(account.mobile))
        account.session_version += 1


async def return_roster(db, user, supervisor_id, body):
    await require_main(db, user)
    await writer_lock(db)
    if supervisor_id == user.staff_profile_uuid:
        raise HTTPException(409, "Choose an additional Admin.")
    manager = await db.get(StaffProfile, supervisor_id, with_for_update=True)
    if not manager or manager.role != "admin":
        raise HTTPException(404, "Admin not found.")
    rows = (
        (
            await db.execute(
                text("""SELECT s.*,p.auth_user_uuid FROM sub_admin_supervision s
        JOIN staff_profiles p ON p.id=s.staff_id JOIN auth_users u ON u.id=p.auth_user_uuid
        WHERE s.supervisor_id=:id AND u.status<>'soft_deleted' ORDER BY s.staff_id
        FOR UPDATE OF s"""),
                {"id": supervisor_id},
            )
        )
        .mappings()
        .all()
    )
    if {row.staff_id: row.version for row in rows} != body.versions:
        raise HTTPException(409, "The roster changed. Refresh and review it again.")
    for row in rows:
        await move_report(db, user, row.staff_id, row, user.staff_profile_uuid)
    await db.commit()


async def change_status(db, user, target, body):
    action = "staff.suspend" if body.status == "suspended" else "staff.restore"
    row, main = await target_row(db, user, target, action)
    check_version(row.version, body.expected_version)
    if row.account_status not in ("active", "pending_password_reset") or row.status not in (
        "active",
        "suspended",
    ):
        raise HTTPException(409, "This account requires Main Admin review.")
    if row.status == "suspended" and row.suspended_by_main and not main:
        raise HTTPException(403, "Only Main Admin can restore this suspension.")
    if row.status != body.status:
        await db.execute(
            update(StaffProfile)
            .where(StaffProfile.id == target)
            .values(
                status=body.status, staff_session_version=StaffProfile.staff_session_version + 1
            )
        )
        await db.execute(
            text(
                "UPDATE sub_admin_supervision SET "
                "version=version+1,suspended_by_main=:protected WHERE staff_id=:id"
            ),
            {"id": target, "protected": main and body.status == "suspended"},
        )
        await revoke_links(db, target)
        await _revoke_all_refresh_tokens(db, row.auth_user_uuid, commit=False)
        await audit(
            db,
            user,
            target,
            change="staff_status",
            previous=row.status,
            current=body.status,
            reason=body.reason,
        )
    await db.commit()


async def invite(db, user, target):
    row, main = await target_row(db, user, target, "staff.invite")
    if not main and await db.scalar(
        text("""SELECT EXISTS (SELECT 1 FROM client_profiles WHERE auth_user_uuid=:uid)
            OR EXISTS (SELECT 1 FROM agent_profiles WHERE auth_user_uuid=:uid)
            OR EXISTS (SELECT 1 FROM staff_profiles WHERE auth_user_uuid=:uid AND id<>:target)"""),
        {"uid": row.auth_user_uuid, "target": target},
    ):
        raise HTTPException(409, "Main Admin must handle onboarding for a shared account.")
    try:
        link, token = await staff_invites.create_invite_link(
            db,
            auth_user_uuid=row.auth_user_uuid,
            actor_uuid=user.id,
            actor_role=user.role,
            staff_profile_uuid=target,
        )
    except staff_invites.StaffInviteNotAllowed:
        raise HTTPException(
            409, "Only active staff awaiting a first password can be invited."
        ) from None
    return {"id": link.id, "share_path": f"/staff-invite/{token}", "expires_at": link.expires_at}
