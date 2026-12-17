"""Round 6, S14: a refused value is reported at the field it was sent in.

Cross-field rules in these schemas used to be reported against the whole body.
Which values are accepted has not changed; only where the refusal points. A
submitted value is never part of the message or the error input.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError, model_validator

from app.schemas.admin import StaffCreateRequest
from app.schemas.attendance import AttendanceAdjustmentInput, AttendanceLeaveInput
from app.schemas.auth import MeUpdateRequest
from app.schemas.field_issues import FieldIssue, field_issues_error, located_errors
from app.schemas.lead_details import LeadDetailsPatch
from app.schemas.payment_runs import BeneficiaryInput
from app.schemas.staff_information import StaffPersonalDetails, today_ist
from app.services import contact_change

DAY = today_ist()
STAFF = {
    "first_name": "Synthetic",
    "last_name": "Staff",
    "mobile": "+919000000000",
    "email": "synthetic@example.com",
}
UNKNOWN = "00000000-0000-4000-8000-000000000001"
LEAVE = {"leave_type": "casual", "half_day": False, "reason": "Family visit"}
COMP_OFF = {"adjustment_type": "comp_off", "reason": "Worked on Sunday"}


def refusals(model: type[BaseModel], body: dict) -> list[tuple[tuple, str]]:
    with pytest.raises(ValidationError) as refused:
        model.model_validate(body)
    errors = refused.value.errors()
    assert all(error["input"] is None for error in errors if error["type"] == "value_error")
    return [(error["loc"], error["msg"]) for error in errors]


def test_located_errors_keep_their_place_inside_a_nested_model() -> None:
    class Inner(BaseModel):
        secret: str

        @model_validator(mode="after")
        def refuse(self):
            raise located_errors(
                [FieldIssue(("secret",), "Not allowed."), FieldIssue(("secret",), "Not allowed.")]
            )

    class Outer(BaseModel):
        inner: Inner

    with pytest.raises(ValidationError) as refused:
        Outer.model_validate({"inner": {"secret": "typed-value"}})
    assert [(e["loc"], e["msg"]) for e in refused.value.errors()] == [
        (("inner", "secret"), "Not allowed.")
    ]
    assert "typed-value" not in str(RequestValidationError(refused.value.errors()).errors())


def test_a_path_parameter_issue_names_the_path() -> None:
    error = field_issues_error([FieldIssue(("staff_id",), "Choose someone.")], source="path")
    assert isinstance(error, HTTPException) and error.status_code == 422
    assert error.detail == [
        {"loc": ["path", "staff_id"], "msg": "Choose someone.", "type": "value_error"}
    ]


@pytest.mark.parametrize(
    ("body", "field", "message"),
    [
        (
            {"start_day": str(DAY), "end_day": str(DAY - timedelta(days=1))},
            "end_day",
            "Choose a leave period of one to 31 days.",
        ),
        (
            {"start_day": str(DAY), "end_day": str(DAY + timedelta(days=31))},
            "end_day",
            "Choose a leave period of one to 31 days.",
        ),
        (
            {"start_day": str(DAY), "end_day": str(DAY + timedelta(days=1)), "half_day": True},
            "half_day",
            "Half-day leave must be within one day.",
        ),
        (
            {"start_day": str(DAY), "end_day": str(DAY), "leave_session": "morning"},
            "leave_session",
            "Choose a session only for half-day leave.",
        ),
    ],
)
def test_leave_rules_point_at_their_field(body: dict, field: str, message: str) -> None:
    assert refusals(AttendanceLeaveInput, {**LEAVE, **body}) == [((field,), message)]


def test_comp_off_rules_point_at_the_day_off() -> None:
    for offset in (0, 31):
        body = {**COMP_OFF, "day": str(DAY), "end_day": str(DAY + timedelta(days=offset))}
        assert refusals(AttendanceAdjustmentInput, body) == [
            (("end_day",), "Choose a comp-off date within 30 days after the day worked.")
        ]
    other = {"adjustment_type": "on_duty", "reason": "Client visit"}
    assert refusals(AttendanceAdjustmentInput, {**other, "day": str(DAY), "end_day": str(DAY)}) == [
        (("end_day",), "Choose a comp-off date only for a comp-off request.")
    ]
    assert AttendanceAdjustmentInput.model_validate(
        {**COMP_OFF, "day": str(DAY), "end_day": str(DAY + timedelta(days=30))}
    )


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"role": "telecaller"}, "business_line"),
        ({"role": "admin", "business_line": "loans"}, "business_line"),
        (
            {"role": "employee", "business_line": "real_estate", "loan_specialty_id": UNKNOWN},
            "loan_specialty_id",
        ),
        (
            {"role": "telecaller", "business_line": "loans", "sub_admin_grants": []},
            "sub_admin_grants",
        ),
    ],
)
def test_staff_account_rules_point_at_their_field(body: dict, field: str) -> None:
    ((loc, _),) = refusals(StaffCreateRequest, {**STAFF, **body})
    assert loc == (field,)


def test_profile_rules_point_at_their_field() -> None:
    tomorrow = str(today_ist() + timedelta(days=1))
    nominee = {
        "name": "Example Nominee",
        "date_of_birth": tomorrow,
        "relationship": "brother",
        "gender": "male",
    }
    assert refusals(StaffPersonalDetails, {"version": 0, "nominee": nominee}) == [
        (("nominee", "date_of_birth"), "Enter a valid nominee date of birth.")
    ]
    married = {"version": 0, "marital_status": "married", "marriage_date": tomorrow}
    assert refusals(StaffPersonalDetails, married) == [
        (("marriage_date",), "Marriage date must be today or earlier.")
    ]
    assert refusals(
        MeUpdateRequest,
        {"first_name": "Asha", "last_name": "Rao", "gender": "self_described"},
    ) == [
        (
            ("gender_self_description",),
            "Describe your gender when self-described is selected.",
        )
    ]
    assert refusals(LeadDetailsPatch, {"name": "   "}) == [
        (("name",), "name cannot be blank; use null to clear it.")
    ]


def test_payment_details_point_at_each_wrong_detail_without_echoing_it() -> None:
    bad_upi = {"method": "vpa", "destination": {"vpa": "not-a-upi-id"}}
    assert refusals(BeneficiaryInput, bad_upi) == [
        (("destination", "vpa"), "Enter a UPI ID like name@bank.")
    ]
    for destination in (
        {},
        {"account_number": "12AB34CD", "ifsc": "WRONGCODE11"},
    ):
        with pytest.raises(ValidationError) as refused:
            BeneficiaryInput.model_validate({"method": "bank_account", "destination": destination})
        assert [(e["loc"], e["msg"]) for e in refused.value.errors()] == [
            (("destination", "account_number"), "Enter a 6 to 18 digit account number."),
            (("destination", "ifsc"), "Enter an 11-character IFSC, like HDFC0001234."),
        ]
        assert "12AB34CD" not in str(refused.value.errors())


def test_payment_details_accept_and_normalize_the_same_values() -> None:
    bank = BeneficiaryInput.model_validate(
        {
            "method": "bank_account",
            "destination": {"account_number": " 123456789012 ", "ifsc": " hdfc0001234 "},
        }
    )
    assert bank.destination.account_number == "123456789012"
    assert bank.destination.ifsc == "HDFC0001234"
    upi = BeneficiaryInput.model_validate(
        {"method": "vpa", "destination": {"vpa": " name@examplebank "}}
    )
    assert upi.destination.vpa == "name@examplebank"
    # Two methods at once still has no single field to blame.
    for body in (
        {"method": "vpa", "destination": {"vpa": "name@examplebank", "ifsc": "HDFC0001234"}},
        {
            "method": "bank_account",
            "destination": {
                "account_number": "123456789012",
                "ifsc": "HDFC0001234",
                "vpa": "name@examplebank",
            },
        },
    ):
        with pytest.raises(ValidationError) as refused:
            BeneficiaryInput.model_validate(body)
        (error,) = refused.value.errors()
        assert error["loc"] == () and "Choose one payment method." in error["msg"]


def test_contact_change_locates_only_the_format_of_the_new_value() -> None:
    """Whether a value belongs to another account, or a password was wrong, is
    never tied to a field."""
    located = contact_change.http_error(contact_change.InvalidValue("Enter a valid mobile number."))
    assert located.status_code == 422
    assert [issue["loc"] for issue in located.detail] == [["body", "value"]]
    for refusal, status in (
        (contact_change.ValueUnavailable("That value cannot be used."), 409),
        (contact_change.WrongPassword(), 403),
    ):
        answer = contact_change.http_error(refusal)
        assert answer.status_code == status
        assert isinstance(answer.detail, str)
