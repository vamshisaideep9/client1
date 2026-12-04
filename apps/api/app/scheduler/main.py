"""Scheduler service entrypoint.

Per the platform rules, APScheduler runs in exactly ONE dedicated service (never in
every API replica). Jobs must be idempotent and must log start, success, failure, and
duration. This bootstrap wires the scheduler and a heartbeat; real jobs (agent-lead
expiry → open pool FR-4.6; 7-year PII purge SRS 5.1) register here as they land.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from functools import wraps
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import delete, func

import app.db.session as db_session
from app.core.config import settings
from app.jobs.assign_unassigned_employee_work import assign_unassigned_employee_work
from app.jobs.assign_unassigned_leads import assign_unassigned_leads
from app.jobs.attendance_rollover import attendance_rollover
from app.jobs.audit_paid_payouts import audit_paid_payouts
from app.jobs.backfill_client_relationship_managers import (
    backfill_client_relationship_managers,
)
from app.jobs.backfill_customer_codes import backfill_customer_codes
from app.jobs.backfill_referral_codes import backfill_referral_codes
from app.jobs.cms_activation import cms_activation
from app.jobs.contest_lifecycle import contest_lifecycle
from app.jobs.dispatch_payment_runs import dispatch_payment_runs
from app.jobs.expire_agent_leads import expire_agent_leads
from app.jobs.managed_media import process_pending_media, purge_expired_private_media
from app.jobs.payroll_autodraft import payroll_autodraft
from app.jobs.purge_agent_application_orphans import purge_agent_application_orphans
from app.jobs.purge_agent_cheque_orphans import purge_agent_cheque_orphans
from app.jobs.purge_banner_image_orphans import purge_banner_image_orphans
from app.jobs.purge_loan_document_orphans import purge_loan_document_orphans
from app.jobs.purge_personalization_locations import purge_personalization_locations
from app.jobs.purge_property_media import purge_property_media
from app.jobs.purge_task_document_orphans import purge_task_document_orphans
from app.jobs.reconcile_payout_links import reconcile_payout_links
from app.jobs.reconcile_payouts import reconcile_payouts
from app.jobs.remind_agent_lead_expiry import remind_agent_lead_expiry
from app.jobs.retention_purge import retention_purge_job
from app.models.auth import RefreshToken
from app.services.attendance_certificates import purge_expired as purge_attendance_certificates
from app.services.contact_change import expire_stale_changes

logger = logging.getLogger("scheduler")
logging.basicConfig(level=settings.LOG_LEVEL.upper())

# Liveness marker: the scheduler has no HTTP port, so the heartbeat job touches this
# file each run and the container healthcheck asserts its freshness.
HEARTBEAT_FILE = Path("/tmp/scheduler.alive")  # noqa: S108 — container-local, non-sensitive


def _serialized_job[JobResult](
    limiter: asyncio.Semaphore,
    job: Callable[[], Awaitable[JobResult]],
) -> Callable[[], Awaitable[JobResult]]:
    """Serialize bounded operational jobs while leaving liveness independent."""

    @wraps(job)
    async def run() -> JobResult:
        async with limiter:
            return await job()

    return run


def _mark_alive() -> None:
    HEARTBEAT_FILE.touch(exist_ok=True)


async def heartbeat() -> None:
    """Idempotent liveness job — proves the scheduler loop is running."""
    started = time.monotonic()
    logger.info("job.heartbeat.start")
    try:
        _mark_alive()
    except Exception:
        logger.exception("job.heartbeat.failed")
        raise
    else:
        logger.info("job.heartbeat.success duration_ms=%d", (time.monotonic() - started) * 1000)


async def prune_expired_refresh_tokens() -> None:
    """Delete naturally-expired refresh tokens so the table cannot grow unbounded.

    Every rotation inserts a new row and only flips the old one to revoked=True, so
    without pruning the table grows one row per refresh forever, degrading the
    token_hash lookup on every /refresh + /logout. Deleting only rows past
    expires_at is safe: an expired token is already rejected by the expiry check
    (revoked or not), so this removes nothing a live request could still use.
    Idempotent — a second run finds nothing new. Runs on the app superuser session
    (bypasses RLS), same as lead capture.
    """
    started = time.monotonic()
    logger.info("job.prune_refresh_tokens.start")
    try:
        # Resolve the sessionmaker at call time (not an import-bound name) so the
        # test suite's NullPool rebind is honoured; in production this is the
        # normal pooled engine.
        async with db_session.AsyncSessionLocal() as session:
            result = await session.execute(
                delete(RefreshToken).where(RefreshToken.expires_at < func.now())
            )
            await session.commit()
            deleted = result.rowcount
    except Exception:
        logger.exception("job.prune_refresh_tokens.failed")
        raise
    else:
        logger.info(
            "job.prune_refresh_tokens.success deleted=%d duration_ms=%d",
            deleted,
            (time.monotonic() - started) * 1000,
        )


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    operational_limiter = asyncio.Semaphore(settings.SCHEDULER_JOB_CONCURRENCY)

    def add_operational_job(
        job: Callable[[], Awaitable[object]],
        **kwargs: object,
    ) -> None:
        scheduler.add_job(_serialized_job(operational_limiter, job), **kwargs)

    scheduler.add_job(
        heartbeat,
        trigger="interval",
        minutes=1,
        id="heartbeat",
        max_instances=1,  # no overlapping runs
        coalesce=True,  # collapse missed runs into one
        replace_existing=True,  # idempotent registration on restart
    )
    add_operational_job(
        prune_expired_refresh_tokens,
        trigger="interval",
        hours=24,  # daily housekeeping; expired tokens are not time-critical
        id="prune_refresh_tokens",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        expire_stale_changes,
        trigger="interval",
        minutes=15,  # CS-025: an abandoned change keeps its raw new value for
        # at most one window plus this interval
        id="expire_contact_changes",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        backfill_customer_codes,
        trigger="interval",
        hours=6,  # safety net; registration provisions codes synchronously, so hits are ~0
        id="backfill_customer_codes",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        backfill_referral_codes,
        trigger="interval",
        hours=6,  # safety net; GET /referrals/me self-heals on visit, so hits
        # trend toward 0 as the active client population opens the page
        id="backfill_referral_codes",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        backfill_client_relationship_managers,
        trigger="interval",
        hours=6,  # round 4 slice 11: first-run backfill, then a safety net that
        # repairs clients of deactivated or deleted Relationship Managers
        id="backfill_client_relationship_managers",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        dispatch_payment_runs,
        trigger="interval",
        seconds=30,
        id="dispatch_payment_runs",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        reconcile_payouts,
        trigger="interval",
        minutes=15,  # settle stuck live payouts; a no-op in mock mode (main/dev)
        id="reconcile_payouts",
        max_instances=1,  # never overlap a sweep with itself
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        audit_paid_payouts,
        trigger="interval",
        hours=24,  # reversals are bank-side/slow, not a webhook-delivery race —
        # daily bounds RazorpayX API load; a no-op in mock mode (main/dev)
        id="audit_paid_payouts",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        reconcile_payout_links,
        trigger="interval",
        minutes=30,  # repairs a display bug (stuck accrued/pending row), not a
        # money-safety gap — runs in mock AND live mode, unlike the two jobs above
        id="reconcile_payout_links",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_agent_application_orphans,
        trigger="interval",
        hours=24,  # storage cost cleanup, not time-critical
        id="purge_agent_application_orphans",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_loan_document_orphans,
        trigger="interval",
        hours=24,  # storage cost cleanup, not time-critical
        id="purge_loan_document_orphans",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_agent_cheque_orphans,
        trigger="interval",
        hours=24,  # private financial document cleanup, not time-critical
        id="purge_agent_cheque_orphans",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_task_document_orphans,
        trigger="interval",
        hours=24,  # storage cost cleanup, not time-critical
        id="purge_task_document_orphans",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_banner_image_orphans,
        trigger="interval",
        hours=24,  # storage cost cleanup, not time-critical
        id="purge_banner_image_orphans",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_property_media,
        trigger="interval",
        hours=24,
        id="purge_property_media",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        process_pending_media,
        trigger="interval",
        minutes=1,
        id="process_pending_media",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_expired_private_media,
        trigger="interval",
        hours=24,
        id="purge_expired_private_media",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_attendance_certificates,
        trigger="interval",
        minutes=15,
        id="purge_attendance_certificates",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        purge_personalization_locations,
        trigger="interval",
        hours=24,
        id="purge_personalization_locations",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        cms_activation,
        trigger="interval",
        minutes=5,  # bounds worst-case publish latency: 5 min here + the
        # homepage's 60s ISR window puts a banner live within ~6 min of its
        # starts_at. Cost is 4 indexed UPDATEs matching 0 rows most ticks.
        id="cms_activation",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        attendance_rollover,
        trigger="cron",
        minute="*/5",
        timezone="Asia/Kolkata",
        id="attendance_rollover",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        payroll_autodraft,
        trigger="cron",
        day=1,
        hour=6,
        minute=0,
        timezone="Asia/Kolkata",  # CS-032: previous month's drafts on the 1st
        id="payroll_autodraft",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=12 * 60 * 60,  # a scheduler restart that morning still runs it
        replace_existing=True,
    )
    add_operational_job(
        contest_lifecycle,
        trigger="interval",
        minutes=1,
        id="contest_lifecycle",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        assign_unassigned_leads,
        trigger="interval",
        minutes=15,
        id="assign_unassigned_leads",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        assign_unassigned_employee_work,
        trigger="interval",
        minutes=15,
        id="assign_unassigned_employee_work",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        expire_agent_leads,
        trigger="interval",
        minutes=15,
        id="expire_agent_leads",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        remind_agent_lead_expiry,
        trigger="interval",
        hours=1,  # reminder is day-granular; hourly is ample
        id="remind_agent_lead_expiry",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    add_operational_job(
        retention_purge_job,
        trigger="interval",
        hours=24,  # compliance cleanup, not time-critical
        id="retention_purge",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    return scheduler


async def main() -> None:
    scheduler = build_scheduler()
    _mark_alive()  # fresh marker immediately so the healthcheck passes before the first run
    scheduler.start()
    logger.info("scheduler.startup env=%s jobs=%d", settings.ENV, len(scheduler.get_jobs()))
    try:
        # Keep the event loop alive; APScheduler runs jobs in the background.
        await asyncio.Event().wait()
    finally:
        scheduler.shutdown(wait=False)
        logger.info("scheduler.shutdown")


if __name__ == "__main__":
    with suppress(KeyboardInterrupt, SystemExit):
        asyncio.run(main())
