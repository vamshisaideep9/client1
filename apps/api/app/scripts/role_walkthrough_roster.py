"""Fixed accounts and calendar for the role walkthrough seed (seed_role_walkthrough).

Nothing here touches the database, so the roster's shape, its mobile range and
its grants can be checked without PostgreSQL.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID, uuid5

from app.schemas.sub_admin_access import SubAdminGrant, validate_grants
from app.scripts.seed_helpers import dev_seed_email

NAMESPACE = UUID("8d3f6b2e-41c7-4a9d-b5e0-2c71f94a6d13")
# Accounts use +91 93000 001xx; unregistered prospects (leads and referred
# numbers) use +91 93000 002xx and 003xx. No other seeder or test uses +91 930.
MOBILE_PREFIX = "+9193000"
ACCOUNT_RANGE = ("+919300000101", "+919300000199")
PROSPECT_RANGE = ("+919300000201", "+919300000399")
# The format every Indian mobile in the app follows (schemas/chat_inquiries.py).
INDIAN_MOBILE = re.compile(r"^\+91[6-9]\d{9}$")

LINES = ("loans", "real_estate")
LINE_LABELS = {"loans": "Loans", "real_estate": "Real Estate", None: "Both departments"}
SHORT = {"loans": "LN", "real_estate": "RE"}

# Today is 2026-12-04 in IST when this was written. The months are fixed so a
# later rerun finds the same records instead of creating new ones.
AUGUST = date(2026, 8, 1)
PAY_MONTHS = (date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1))
DECEMBER = date(2026, 12, 1)
LAST_FIXTURE_DAY = date(2026, 12, 3)
EARLIEST_RUN_DAY = date(2026, 12, 1)  # November must be complete


def wt_uuid(key: str) -> UUID:
    return uuid5(NAMESPACE, f"role-walkthrough-v1:{key}")


def month_end(month: date) -> date:
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


@dataclass(frozen=True, slots=True)
class Person:
    key: str
    role: str  # admin | sub_admin | telecaller | employee | agent | client
    line: str | None
    first_name: str
    last_name: str
    mobile: str
    code: str
    checks: str
    title: str = ""

    @property
    def email(self) -> str:
        return dev_seed_email(f"walkthrough.{self.key}@example.com")

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def label(self) -> str:
        return (
            self.title
            or {
                "admin": "Admin",
                "sub_admin": "Sub Admin",
                "telecaller": "Telecaller",
                "employee": "Officer",
                "agent": "Agent",
                "client": "Client",
            }[self.role]
        )

    @property
    def staff(self) -> bool:
        return self.role in ("admin", "sub_admin", "telecaller", "employee")


def _line_people(line: str, base: int, names: list[tuple[str, str]]) -> list[Person]:
    s = SHORT[line]
    label = LINE_LABELS[line]

    def m(offset: int) -> str:
        return f"+9193000001{base + offset:02d}"

    return [
        Person(
            f"am-{line}",
            "sub_admin",
            line,
            *names[0],
            m(0),
            f"WT-AM-{s}",
            f"Payments: salary and other payment runs, payment settings, advances, "
            f"statutory details, Team Manager requests, earnings statements ({label})",
            "Account Manager",
        ),
        Person(
            f"tm-{line}",
            "sub_admin",
            line,
            *names[1],
            m(1),
            f"WT-TM-{s}",
            "My team: leads (Resubmitted, Expired, Reassigned, Product, Telecaller, Officer), "
            "tasks, attendance recommendations, team payroll and requests",
            "Team Manager",
        ),
        Person(
            f"rm-{line}",
            "sub_admin",
            line,
            *names[2],
            m(2),
            f"WT-RM-{s}",
            "Relationships: Agents and Clients tabs, client records with references, notes",
            "Relationship Manager",
        ),
        Person(
            f"tc-{line}-1",
            "telecaller",
            line,
            *names[3],
            m(3),
            f"WT-TC-{s}1",
            "My pay: payslips, receipts; Attendance codes and requests; assigned leads",
        ),
        Person(
            f"tc-{line}-2",
            "telecaller",
            line,
            *names[4],
            m(4),
            f"WT-TC-{s}2",
            "My pay: payslips with advance and recovery; Attendance; resubmitted leads",
        ),
        Person(
            f"of-{line}-1",
            "employee",
            line,
            *names[5],
            m(5),
            f"WT-OF-{s}1",
            "My pay: payslips, retried or reversed transfer; Attendance (WOH, comp-off, OD)",
        ),
        Person(
            f"of-{line}-2",
            "employee",
            line,
            *names[6],
            m(6),
            f"WT-OF-{s}2",
            "My pay: contest prize, income tax, cheque or advance; tasks; Attendance",
        ),
        Person(
            f"ag-{line}-1",
            "agent",
            line,
            *names[7],
            m(7),
            f"WT-AG-{s}1",
            "Earnings: commissions, contest prize, statement week/month/year, GST and TDS",
        ),
        Person(
            f"ag-{line}-2",
            "agent",
            line,
            *names[8],
            m(8),
            f"WT-AG-{s}2",
            "Leads: Expired and Resubmitted; Earnings: failed and paid commissions",
        ),
        Person(
            f"cl-{line}-1",
            "client",
            line,
            *names[9],
            m(9),
            f"WT-CL-{s}1",
            "Referrals: statement and receipts; home: Relationship Manager (via Agent)",
        ),
        Person(
            f"cl-{line}-2",
            "client",
            line,
            *names[10],
            m(10),
            f"WT-CL-{s}2",
            "Referrals: statement; home: Relationship Manager (least-loaded)",
        ),
        Person(
            f"cl-{line}-3",
            "client",
            line,
            *names[11],
            m(11),
            f"WT-CL-{s}3",
            "Referrals: statement; home: Relationship Manager set by Admin, or none",
        ),
    ]


ROSTER: tuple[Person, ...] = (
    Person(
        "admin",
        "admin",
        None,
        "Arjun",
        "Mehta",
        "+919300000101",
        "WT-ADM-01",
        "Payments: Needs your approval, released runs, retries; Attendance close; Leads",
        "Admin (approver)",
    ),
    Person(
        "all-access",
        "sub_admin",
        None,
        "Nisha",
        "Kapoor",
        "+919300000102",
        "WT-SA-ALL",
        "Everything a Sub Admin can see: Team Manager, Account Manager and Relationship "
        "Manager on both departments",
        "Sub Admin (all assignments)",
    ),
    *_line_people(
        "loans",
        11,
        [
            ("Kavya", "Sharma"),
            ("Rahul", "Verma"),
            ("Divya", "Nair"),
            ("Sneha", "Patil"),
            ("Vikram", "Joshi"),
            ("Anil", "Kumar"),
            ("Pooja", "Iyer"),
            ("Ramesh", "Gupta"),
            ("Farah", "Khan"),
            ("Suresh", "Rao"),
            ("Meena", "Pillai"),
            ("Arif", "Hussain"),
        ],
    ),
    *_line_people(
        "real_estate",
        31,
        [
            ("Lata", "Menon"),
            ("Karthik", "Reddy"),
            ("Swati", "Desai"),
            ("Ravi", "Shankar"),
            ("Neha", "Bansal"),
            ("Gautam", "Das"),
            ("Ishita", "Roy"),
            ("Prakash", "Yadav"),
            ("Zoya", "Mirza"),
            ("Harish", "Naidu"),
            ("Anjali", "Saxena"),
            ("Deepak", "Chauhan"),
        ],
    ),
)
BY_KEY = {person.key: person for person in ROSTER}
PAYROLL_STAFF = tuple(p for p in ROSTER if p.role in ("telecaller", "employee"))


def prospect_mobile(number: int) -> str:
    """An unregistered number in this seed's range (201-399)."""
    if not 201 <= number <= 399:
        raise ValueError("Prospect numbers run from 201 to 399.")
    return f"+919300000{number:03d}"


def _grant(assignment: str, line: str, actions: list[str], agents=()) -> SubAdminGrant:
    return SubAdminGrant(
        assignment=assignment,
        business_line=line,
        actions=actions,
        agent_profile_ids=list(agents),
    )


def grants_for(key: str, agent_ids: dict[str, UUID] | None = None) -> list[SubAdminGrant]:
    """The per-line assignments each walkthrough Sub Admin holds.

    ``agent_ids`` maps Agent roster keys to their profile ids; each department's
    Relationship Manager holds that department's two walkthrough Agents.
    """
    agent_ids = agent_ids or {}
    if key == "all-access":
        grants = [
            _grant(assignment, line, actions)
            for line in LINES
            for assignment, actions in (
                ("team_manager", ["view", "edit", "review"]),
                ("account_manager", ["view", "prepare", "payroll"]),
                ("relationship_manager", ["view", "follow_up"]),
            )
        ]
        return validate_grants(grants)
    kind, line = key.split("-", 1)
    if kind == "am":
        return validate_grants([_grant("account_manager", line, ["view", "prepare", "payroll"])])
    if kind == "tm":
        return validate_grants([_grant("team_manager", line, ["view", "edit", "review"])])
    if kind == "rm":
        agents = [agent_ids[f"ag-{line}-{n}"] for n in (1, 2) if f"ag-{line}-{n}" in agent_ids]
        return validate_grants(
            [_grant("relationship_manager", line, ["view", "follow_up"], agents)]
        )
    raise KeyError(key)


SUB_ADMIN_KEYS = tuple(p.key for p in ROSTER if p.role == "sub_admin")
