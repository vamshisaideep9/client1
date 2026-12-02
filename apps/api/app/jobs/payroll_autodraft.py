"""Monthly payroll draft generation on the 1st (Asia/Kolkata) for the previous month (CS-032)."""

from datetime import datetime

from app.services.payroll_drafts import generate, scheduled_month


async def payroll_autodraft(now: datetime | None = None) -> dict[str, str]:
    """Create each department's unowned draft if attendance is closed, otherwise remind.

    Idempotent: a department that already has its regular run is left unchanged.
    """
    return await generate(scheduled_month(now), note="Monthly schedule", remind=True)
