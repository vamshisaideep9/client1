"""Bounded retry for field tasks and ready pickups awaiting an Employee.

Round 6 S8: each pass first runs the field-work chain fallbacks (a request
whose Telecaller has no Team Manager skips approval; a request whose Officers'
Team Manager did not assign within 24 hours, or that has none, is assigned by
round-robin), then the existing pool retry.
"""

from __future__ import annotations

import logging
import time

import app.db.session as db_session
from app.services.employee_assignment import (
    assign_employee_work_batch,
    notify_employee_assignments,
)
from app.services.field_work import (
    FieldWorkFallbackResult,
    notify_field_work_notices,
    run_field_work_fallbacks,
)

logger = logging.getLogger("scheduler")


async def assign_unassigned_employee_work() -> dict[str, int]:
    started = time.monotonic()
    logger.info("job.assign_unassigned_employee_work.start")
    try:
        try:
            async with db_session.AsyncSessionLocal() as session:
                fallbacks = await run_field_work_fallbacks(session)
        except Exception:
            # The pool retry below still runs; the next pass tries again.
            logger.exception("job.assign_unassigned_employee_work.field_work_failed")
            fallbacks = FieldWorkFallbackResult()
        async with db_session.AsyncSessionLocal() as session:
            attempted, notices = await assign_employee_work_batch(session)
        await notify_field_work_notices(fallbacks.manager_notices)
        await notify_employee_assignments([*fallbacks.officer_notices, *notices])
    except Exception:
        logger.exception("job.assign_unassigned_employee_work.failed")
        raise
    logger.info(
        "job.assign_unassigned_employee_work.success attempted=%d assigned=%d "
        "field_work_skipped=%d field_work_auto_assigned=%d duration_ms=%d",
        attempted,
        len(notices),
        fallbacks.skipped,
        fallbacks.auto_assigned,
        (time.monotonic() - started) * 1000,
    )
    return {
        "attempted": attempted,
        "assigned": len(notices),
        "field_work_skipped": fallbacks.skipped,
        "field_work_auto_assigned": fallbacks.auto_assigned,
    }
