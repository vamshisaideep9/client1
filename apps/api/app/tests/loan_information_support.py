"""Synthetic fixtures for progression tests."""

from uuid import UUID

from app.db import session
from app.models.loan import LoanApplicationDetails

INFORMATION = {
    "gender": "Female",
    "marital_status": "Single",
    "qualification": "Graduate",
    "address": "Synthetic test residence",
    "pin": "500001",
    "dob": "1990-01-01",
    "employment": {
        "kind": "salaried",
        "employer": "Example",
        "total_months": 48,
        "employer_months": 24,
        "net_monthly_salary": "60000",
        "location": "Example",
        "pin": "500001",
        "work_mode": "hybrid",
    },
    "no_running_loans": True,
    "debts": [],
    "amount_requested": "500000",
}
DISBURSEMENT = {
    "kind": "fresh",
    "product": "Home",
    "bank": "Example bank",
    "disbursed_on": "2026-01-01",
    "rate": "8.5",
    "tenure_months": 36,
    "bt_amount": "0",
    "direct_amount": "480000",
    "direct_cheque": "deposited",
}


async def with_information(application_id: str) -> str:
    async with session.AsyncSessionLocal() as db:
        db.add(LoanApplicationDetails(application_id=UUID(application_id), information=INFORMATION))
        await db.commit()
    return application_id
