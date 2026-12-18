"""Backfill and repair client Relationship Managers (round 4, slice 11).

Clients get a Relationship Manager automatically when they have a record on a
department (``services.client_relationships.ensure_assigned``). This job is
the idempotent backstop that also performs the one-time backfill after the
migration:

1. Repairs assignments whose RM was deactivated, deleted or lost the grant
   outside the Sub Admin access editor: each moves to the least-loaded active
   RM on the department, else the client becomes unassigned (audited, no
   actor). A suspended RM keeps their clients.
2. Assigns every active client profile that has a record on its department
   and no RM, on departments that have an RM, using the same rule as the
   first-record hook (the introducing Agent's RM, else the least-loaded RM).
   A client the Main Admin explicitly left without an RM is skipped.

A second run with nothing changed in between does nothing. Each client is
committed on its own and each run is bounded, so a large first backfill
completes over several runs.

Runs on the app owner session (RLS bypass), like the other scheduler jobs.
Run once by hand after deploying with
``python -m app.jobs.backfill_client_relationship_managers``.
"""

from __future__ import annotations

import asyncio
import logging
import time

import app.db.session as db_session
from app.services.client_relationships import SweepResult, sweep

logger = logging.getLogger("scheduler")

# Bound each run; a larger backlog continues on the next run.
_SCAN_LIMIT = 500


async def backfill_client_relationship_managers() -> SweepResult:
    started = time.monotonic()
    logger.info("job.backfill_client_relationship_managers.start")
    try:
        # Resolve the sessionmaker at call time so the test suite's NullPool
        # rebind is honoured; production uses the pooled engine.
        async with db_session.AsyncSessionLocal() as session:
            result = await sweep(session, limit=_SCAN_LIMIT)
    except Exception:
        logger.exception("job.backfill_client_relationship_managers.failed")
        raise
    logger.info(
        "job.backfill_client_relationship_managers.success repaired=%d assigned=%d duration_ms=%d",
        result.repaired,
        result.assigned,
        (time.monotonic() - started) * 1000,
    )
    return result


if __name__ == "__main__":  # pragma: no cover - operator entry point
    logging.basicConfig(level=logging.INFO)
    asyncio.run(backfill_client_relationship_managers())
