"""Human-readable references for loan applications, property deals and
credit-card or insurance enquiries, mirroring the lead reference
(``core/lead_reference.py``, ``LD-00000123``).

- ``LoanApplication``: ``loan_applications.application_number``, ``LN-``.
- ``PropertyDeal``: ``property_deals.deal_number``, ``RE-``.
- ``FinancialServiceEnquiry``: ``financial_service_enquiries.enquiry_number``,
  ``CC-`` for a credit card and ``IN-`` for insurance.

Each number is assigned by its table's sequence default on every insert path
and is immutable afterwards (database triggers, migration ``d9f1b3c5e7a2``).
Credit-card and insurance enquiries share one sequence; the prefix is chosen
by ``product_category``, which the same trigger also freezes, so a reference
never changes and a number is unique across both prefixes. The UUID stays the
primary key and every foreign-key target: references are for display and
search only, and are formatted here and nowhere else.

Unlike the lead reference, these are shown to the client who owns the record
as well as to staff and Agents who can already read it: the client asked for
an application number on their own loans, deals and enquiries. A referring
Client also sees the one loan application attributed to their referral.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Annotated

from fastapi import HTTPException, Query, status
from pydantic import Field

LOAN_APPLICATION_REF_PREFIX = "LN-"
PROPERTY_DEAL_REF_PREFIX = "RE-"
CREDIT_CARD_ENQUIRY_REF_PREFIX = "CC-"
INSURANCE_ENQUIRY_REF_PREFIX = "IN-"
ENQUIRY_REF_PREFIXES: dict[str, str] = {
    "credit_card": CREDIT_CARD_ENQUIRY_REF_PREFIX,
    "insurance": INSURANCE_ENQUIRY_REF_PREFIX,
}
_CATEGORY_BY_PREFIX = {prefix: category for category, prefix in ENQUIRY_REF_PREFIXES.items()}

# A minimum width only: LN-123456789 simply grows past eight digits.
RECORD_REF_MIN_DIGITS = 8
# Longest accepted search input; anything longer cannot be a reference.
RECORD_REF_MAX_INPUT = 32

ApplicationRef = Annotated[
    str,
    Field(
        pattern=r"^LN-\d{8,}$",
        description="Read-only, human-readable loan application reference.",
        examples=["LN-00000123"],
    ),
]
DealRef = Annotated[
    str,
    Field(
        pattern=r"^RE-\d{8,}$",
        description="Read-only, human-readable property deal reference.",
        examples=["RE-00000123"],
    ),
]
EnquiryRef = Annotated[
    str,
    Field(
        pattern=r"^(CC|IN)-\d{8,}$",
        description=(
            "Read-only, human-readable credit-card (CC-) or insurance (IN-) enquiry reference."
        ),
        examples=["CC-00000123"],
    ),
]
# A commission or payout covers either a loan application or a property deal.
RecordRef = Annotated[
    str,
    Field(
        pattern=r"^(LN|RE)-\d{8,}$",
        description="Read-only reference of the loan application (LN-) or property deal (RE-).",
        examples=["LN-00000123"],
    ),
]


def format_record_ref(prefix: str, number: int) -> str:
    """``("LN-", 123)`` -> ``LN-00000123``; ``123456789`` -> ``LN-123456789``."""
    return f"{prefix}{number:0{RECORD_REF_MIN_DIGITS}d}"


def format_optional_record_ref(prefix: str, number: int | None) -> str | None:
    return None if number is None else format_record_ref(prefix, number)


def format_application_ref(number: int) -> str:
    return format_record_ref(LOAN_APPLICATION_REF_PREFIX, number)


def format_deal_ref(number: int) -> str:
    return format_record_ref(PROPERTY_DEAL_REF_PREFIX, number)


def format_enquiry_ref(product_category: str, number: int) -> str:
    """``CC-`` for a credit-card enquiry, ``IN-`` for insurance.

    The database allows only those two categories
    (``ck_financial_service_enquiries_product_category``).
    """
    return format_record_ref(ENQUIRY_REF_PREFIXES[product_category], number)


def format_optional_enquiry_ref(product_category: str | None, number: int | None) -> str | None:
    """None when the number is missing or the category has no prefix."""
    if number is None or product_category not in ENQUIRY_REF_PREFIXES:
        return None
    return format_enquiry_ref(product_category, number)


def format_deal_type_ref(deal_type: str, number: int | None) -> str | None:
    """The ``LN-`` or ``RE-`` reference of a commission's or payout's record."""
    if number is None:
        return None
    prefix = (
        LOAN_APPLICATION_REF_PREFIX if deal_type == "loan_application" else PROPERTY_DEAL_REF_PREFIX
    )
    return format_record_ref(prefix, number)


def _search_pattern(prefixes: Iterable[str]) -> re.Pattern[str]:
    letters = "|".join(re.escape(prefix.rstrip("-")) for prefix in prefixes)
    # 18 significant digits always fit a PostgreSQL bigint.
    return re.compile(rf"(?:({letters})[\s-]?)?0*(\d{{1,18}})", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedRecordRef:
    """A search term's number and the prefix it named (None for a bare number)."""

    prefix: str | None
    number: int


def parse_record_ref(value: str, prefixes: Iterable[str]) -> ParsedRecordRef | None:
    """The record a search term names, or None when it names none.

    Tolerant forms, for example with ``("LN-",)``: ``LN-00000123``, ``ln-123``,
    ``LN 123``, ``LN123`` and a bare ``123``. Leading zeros are ignored. Zero,
    negative numbers, prefixes outside ``prefixes`` (``LD-`` included) and
    anything outside bigint range are not references.
    """
    text = value.strip()
    if not text or len(text) > RECORD_REF_MAX_INPUT:
        return None
    match = _search_pattern(prefixes).fullmatch(text)
    if match is None:
        return None
    number = int(match.group(2))
    if number <= 0:
        return None
    letters = match.group(1)
    return ParsedRecordRef(prefix=f"{letters.upper()}-" if letters else None, number=number)


def parse_application_ref(value: str) -> int | None:
    parsed = parse_record_ref(value, (LOAN_APPLICATION_REF_PREFIX,))
    return None if parsed is None else parsed.number


def parse_deal_ref(value: str) -> int | None:
    parsed = parse_record_ref(value, (PROPERTY_DEAL_REF_PREFIX,))
    return None if parsed is None else parsed.number


@dataclass(frozen=True)
class EnquiryRefSearch:
    """An enquiry search: the number, and the category when a prefix named one."""

    number: int
    product_category: str | None


def parse_enquiry_ref(value: str) -> EnquiryRefSearch | None:
    parsed = parse_record_ref(value, ENQUIRY_REF_PREFIXES.values())
    if parsed is None:
        return None
    category = _CATEGORY_BY_PREFIX[parsed.prefix] if parsed.prefix else None
    return EnquiryRefSearch(number=parsed.number, product_category=category)


def _blank(value: str | None) -> bool:
    return value is None or not value.strip()


def application_number_filter(
    application_ref: str | None = Query(
        default=None,
        max_length=RECORD_REF_MAX_INPUT,
        description=(
            "Exact loan application reference, e.g. LN-00000123, ln-123 or 123. "
            "It narrows the caller's existing scope and never widens it."
        ),
    ),
) -> int | None:
    """Query dependency for loan application lists: the number to match, if any."""
    if _blank(application_ref):
        return None
    assert application_ref is not None
    number = parse_application_ref(application_ref)
    if number is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Enter a loan application reference such as LN-00000123.",
        )
    return number


def deal_number_filter(
    deal_ref: str | None = Query(
        default=None,
        max_length=RECORD_REF_MAX_INPUT,
        description=(
            "Exact property deal reference, e.g. RE-00000123, re-123 or 123. "
            "It narrows the caller's existing scope and never widens it."
        ),
    ),
) -> int | None:
    """Query dependency for property deal lists: the number to match, if any."""
    if _blank(deal_ref):
        return None
    assert deal_ref is not None
    number = parse_deal_ref(deal_ref)
    if number is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Enter a property deal reference such as RE-00000123.",
        )
    return number


def enquiry_ref_filter(
    enquiry_ref: str | None = Query(
        default=None,
        max_length=RECORD_REF_MAX_INPUT,
        description=(
            "Exact credit-card or insurance enquiry reference, e.g. CC-00000123, "
            "IN-00000123 or 123. It narrows the caller's existing scope and never widens it."
        ),
    ),
) -> EnquiryRefSearch | None:
    """Query dependency for enquiry lists: the number (and category) to match, if any."""
    if _blank(enquiry_ref):
        return None
    assert enquiry_ref is not None
    search = parse_enquiry_ref(enquiry_ref)
    if search is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Enter an enquiry reference such as CC-00000123 or IN-00000123.",
        )
    return search
