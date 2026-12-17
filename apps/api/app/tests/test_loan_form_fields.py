"""Round 6 S10: loan application form fields.

"In loan application forms: change the DOB from required to optional. The
total work experience should be in years and months." and "In business loan
application forms: change the 'business constitution' label to 'Type of
ownership'."

Covers the form schema's whole-number bounds and side-by-side layout, answer
errors located at their field, migration f239a2b3c4e7 (pure transform, then
upgrade/downgrade against transaction-local shadow tables) and the published
forms at head.
"""

from __future__ import annotations

import copy
import json
import uuid
from datetime import date
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import text

from app.schemas.financial_products import (
    FormAnswersValidationError,
    FormFieldDefinition,
    ProductFormDefinition,
    ensure_category_form,
    validate_form_answers,
)
from conftest import full_registration, loan_application_payload

from .test_loan_config_api import _admin_headers

MIGRATION = "f239a2b3c4e7"


def _migration(revision: str = MIGRATION):
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "alembic"))
    return ScriptDirectory.from_config(config).get_revision(revision).module


def _field(key: str, input_type: str = "text", **extra: object) -> dict[str, object]:
    return {"key": key, "label": key.replace("_", " ").title(), "input_type": input_type, **extra}


def _form(*fields: dict[str, object], **section: object) -> ProductFormDefinition:
    return ProductFormDefinition.model_validate(
        {"sections": [{"key": "details", "title": "Details", "fields": list(fields), **section}]}
    )


def _experience_form() -> ProductFormDefinition:
    return _form(
        _field("date_of_birth", "date", required=False),
        _field("work_experience_years", "integer"),
        _field(
            "work_experience_months", "integer", min_value=0, max_value=11, beside_previous=True
        ),
        _field("requested_amount", "currency"),
    )


def _issues(form: ProductFormDefinition, answers: dict) -> tuple:
    with pytest.raises(FormAnswersValidationError) as caught:
        validate_form_answers(form, answers)
    return caught.value.issues


# ---------------------------------------------------------------------------
# Schema: whole-number bounds, layout and located answer errors
# ---------------------------------------------------------------------------


def test_months_must_be_a_whole_number_from_0_to_11() -> None:
    form = _experience_form()
    base = {"work_experience_years": "5", "requested_amount": "100000"}
    for months in ("0", "11"):
        assert (
            validate_form_answers(form, {**base, "work_experience_months": months})[
                "work_experience_months"
            ]
            == months
        )
    assert _issues(form, {**base, "work_experience_months": "12"}) == (
        ("work_experience_months", "Work Experience Months must be between 0 and 11."),
    )
    assert _issues(form, {**base, "work_experience_months": "-1"}) == (
        ("work_experience_months", "Work Experience Months must be a valid whole number."),
    )


def test_one_sided_bounds_read_naturally() -> None:
    at_least = _form(
        _field("count", "integer", min_value=2), _field("requested_amount", "currency")
    )
    at_most = _form(_field("count", "integer", max_value=3), _field("requested_amount", "currency"))
    answers = {"requested_amount": "1000"}
    assert _issues(at_least, {**answers, "count": "1"}) == (("count", "Count must be 2 or more."),)
    assert _issues(at_most, {**answers, "count": "4"}) == (("count", "Count must be 3 or less."),)


def test_only_whole_number_fields_take_bounds() -> None:
    with pytest.raises(ValidationError, match="Only whole-number fields"):
        FormFieldDefinition.model_validate(_field("city", "text", min_value=1))
    with pytest.raises(ValidationError, match="minimum must not be greater"):
        FormFieldDefinition.model_validate(_field("count", "integer", min_value=5, max_value=4))
    with pytest.raises(ValidationError):
        FormFieldDefinition.model_validate(_field("count", "integer", min_value=-1))


def test_two_fields_at_most_share_a_row_and_never_a_full_width_one() -> None:
    _experience_form()  # a valid pair
    refused = {
        "The first field in a section": (_field("months", "integer", beside_previous=True),),
        "beside a long text": (
            _field("notes", "textarea"),
            _field("months", "integer", beside_previous=True),
        ),
        "Only two fields": (
            _field("a", "integer"),
            _field("b", "integer", beside_previous=True),
            _field("c", "integer", beside_previous=True),
        ),
        "take a full row": (
            _field("a", "integer"),
            _field("notes", "textarea", beside_previous=True),
        ),
    }
    for message, fields in refused.items():
        with pytest.raises(ValidationError, match=message):
            _form(*fields, _field("requested_amount", "currency"))


def test_every_problem_is_reported_at_its_field() -> None:
    form = _experience_form()
    issues = _issues(
        form,
        {
            "date_of_birth": date(date.today().year - 10, 1, 1).isoformat(),
            "work_experience_months": "13",
            "full_name": "Untrusted",
        },
    )
    assert issues == (
        (None, "The form contains fields that are no longer available."),
        ("date_of_birth", "Date Of Birth must correspond to an age between 18 and 100."),
        ("work_experience_years", "Work Experience Years is required."),
        ("work_experience_months", "Work Experience Months must be between 0 and 11."),
        ("requested_amount", "Requested Amount is required."),
    )
    assert str(FormAnswersValidationError(issues=issues)) == issues[0][1]


def test_an_optional_date_of_birth_may_be_left_out_but_is_checked_when_given() -> None:
    form = _experience_form()
    answers = {
        "work_experience_years": "3",
        "work_experience_months": "4",
        "requested_amount": "250000",
    }
    assert "date_of_birth" not in validate_form_answers(form, answers)
    assert validate_form_answers(form, {**answers, "date_of_birth": ""}) == {
        **answers,
        "requested_amount": "250000.00",
    }
    assert (
        validate_form_answers(form, {**answers, "date_of_birth": "1990-05-01"})["date_of_birth"]
        == "1990-05-01"
    )
    assert _issues(form, {**answers, "date_of_birth": "1900-01-01"})[0][0] == "date_of_birth"


# ---------------------------------------------------------------------------
# Migration f239a2b3c4e7: the pure form transform
# ---------------------------------------------------------------------------


def _seeded_loan_forms() -> dict[str, dict]:
    seed = _migration("f6a7b8c9d0e1")
    forms = {
        product["name"]: product["form"]
        for product in seed._products()
        if product["category"] == "loan"
    }
    forms["od-and-dod"] = _migration("e2a4c6f8b0d3").FORM
    return forms


def _fields(form: dict) -> dict[str, dict]:
    return {field["key"]: field for section in form["sections"] for field in section["fields"]}


def test_seeded_loan_forms_get_the_round_6_fields() -> None:
    upgrade_form = _migration().upgrade_form
    seeded = _seeded_loan_forms()
    upgraded = {name: upgrade_form(form) for name, form in seeded.items()}

    # School funding has no applicant DOB, constitution or experience field.
    assert upgraded["school-funding"] is None
    for name, form in upgraded.items():
        if form is None:
            continue
        definition = ProductFormDefinition.model_validate(form)
        ensure_category_form("loan", definition)
        assert upgrade_form(form) is None, name  # idempotent
        fields = _fields(form)
        if "date_of_birth" in fields:
            assert fields["date_of_birth"]["required"] is False, name
        if "business_constitution" in fields:
            before = _fields(seeded[name])["business_constitution"]
            assert fields["business_constitution"]["label"] == "Type of Ownership", name
            assert fields["business_constitution"]["options"] == before["options"], name

    assert {
        name for name, form in upgraded.items() if form and "business_constitution" in _fields(form)
    } == {"business-loan", "equipment-financing", "project-funding", "od-and-dod"}

    personal = upgraded["personal-loan"]
    section = next(s for s in personal["sections"] if s["key"] == "employment_and_finance")
    keys = [field["key"] for field in section["fields"]]
    assert keys[keys.index("work_experience_years") + 1] == "work_experience_months"
    years = _fields(personal)["work_experience_years"]
    assert years == _fields(seeded["personal-loan"])["work_experience_years"]
    assert _fields(personal)["work_experience_months"] == {
        "key": "work_experience_months",
        "label": "Total Work Experience (Months)",
        "input_type": "integer",
        "required": True,
        "options": [],
        "placeholder": None,
        "help_text": None,
        "condition": None,
        "min_value": 0,
        "max_value": 11,
        "beside_previous": True,
    }
    # Co-applicant and representative dates of birth stay required.
    assert _fields(upgraded["education-loan"])["co_applicant_date_of_birth"]["required"] is True
    project = _fields(upgraded["project-funding"])
    assert project["authorized_representative_date_of_birth"]["required"] is True
    # The input form is never mutated.
    assert "work_experience_months" not in _fields(seeded["personal-loan"])


def test_the_transform_keeps_admin_choices() -> None:
    upgrade_form = _migration().upgrade_form
    conditional = {
        "sections": [
            {
                "key": "work",
                "title": "Work",
                "fields": [
                    _field("employment", "select", options=[{"value": "salaried", "label": "S"}]),
                    _field(
                        "work_experience_years",
                        "integer",
                        required=False,
                        condition={"field_key": "employment", "equals": "salaried"},
                    ),
                    _field("requested_amount", "currency"),
                ],
            }
        ]
    }
    months = _fields(upgrade_form(conditional))["work_experience_months"]
    assert months["required"] is False
    assert months["condition"] == {"field_key": "employment", "equals": "salaried"}
    ProductFormDefinition.model_validate(upgrade_form(conditional))

    already = {
        "sections": [
            {
                "key": "work",
                "title": "Work",
                "fields": [
                    _field("date_of_birth", "date", required=False),
                    _field("business_constitution", "text", label="Type of Ownership"),
                    _field("work_experience_years", "integer"),
                    _field("requested_amount", "currency"),
                    _field("work_experience_months", "integer"),
                ],
            }
        ]
    }
    assert upgrade_form(already) is None

    full = {
        "sections": [
            {
                "key": "work",
                "title": "Work",
                "fields": [
                    _field("date_of_birth", "date"),
                    _field("work_experience_years", "integer"),
                    *(_field(f"extra_{index}") for index in range(27)),
                    _field("requested_amount", "currency"),
                ],
            }
        ]
    }
    upgraded = upgrade_form(full)
    assert "work_experience_months" not in _fields(upgraded)
    assert _fields(upgraded)["date_of_birth"]["required"] is False
    ProductFormDefinition.model_validate(upgraded)


# ---------------------------------------------------------------------------
# Migration f239a2b3c4e7: upgrade and downgrade on shadow tables
# ---------------------------------------------------------------------------


_SHADOW_TABLES = (
    "CREATE TEMP TABLE loan_types (LIKE public.loan_types INCLUDING ALL) ON COMMIT DROP",
    "CREATE TEMP TABLE audit_log (LIKE public.audit_log INCLUDING ALL) ON COMMIT DROP",
    "CREATE TEMP TABLE loan_applications (loan_type_id uuid, form_version int) ON COMMIT DROP",
    "CREATE TEMP TABLE financial_service_enquiries (product_id uuid, form_version int) "
    "ON COMMIT DROP",
)


def _insert_product(connection, name: str, category: str, version: int, form: dict) -> uuid.UUID:
    product_id = uuid.uuid4()
    connection.execute(
        text(
            "INSERT INTO loan_types (id, name, label, active, category, display_order, "
            "form_version, custom_fields) VALUES (:id, :name, :name, true, :category, 1, "
            ":version, CAST(:form AS jsonb))"
        ),
        {
            "id": product_id,
            "name": name,
            "category": category,
            "version": version,
            "form": json.dumps(form),
        },
    )
    return product_id


def _product(connection, product_id: uuid.UUID) -> dict:
    return dict(
        connection.execute(
            text("SELECT form_version, custom_fields FROM loan_types WHERE id = :id"),
            {"id": product_id},
        )
        .mappings()
        .one()
    )


@pytest.mark.asyncio
async def test_migration_publishes_audited_versions_and_downgrades_safely() -> None:
    import app.db.session as session_module

    migration = _migration()
    seeded = _seeded_loan_forms()
    card_form = next(
        product["form"]
        for product in _migration("f6a7b8c9d0e1")._products()
        if product["name"] == "credit-cards"
    )
    async with session_module.AsyncSessionLocal() as db:
        connection = await db.connection()

        def verify(sync_connection):
            # Transaction-local shadows: the real catalogue, audit log and
            # applications are never touched, and everything rolls back.
            for statement in _SHADOW_TABLES:
                sync_connection.execute(text(statement))
            personal = _insert_product(
                sync_connection, "personal-loan", "loan", 4, seeded["personal-loan"]
            )
            business = _insert_product(
                sync_connection, "business-loan", "loan", 1, seeded["business-loan"]
            )
            school = _insert_product(
                sync_connection, "school-funding", "loan", 2, seeded["school-funding"]
            )
            card = _insert_product(sync_connection, "credit-cards", "credit_card", 3, card_form)

            with Operations.context(MigrationContext.configure(sync_connection)):
                migration.upgrade()

                after = _product(sync_connection, personal)
                assert after["form_version"] == 5
                assert after["custom_fields"] == migration.upgrade_form(seeded["personal-loan"])
                assert _product(sync_connection, business)["form_version"] == 2
                # No change needed, or not a loan form: same version, same form.
                assert _product(sync_connection, school) == {
                    "form_version": 2,
                    "custom_fields": seeded["school-funding"],
                }
                assert _product(sync_connection, card) == {
                    "form_version": 3,
                    "custom_fields": card_form,
                }
                audits = (
                    sync_connection.execute(
                        text(
                            "SELECT entity_uuid, actor_uuid, business_line::text AS line, detail "
                            "FROM audit_log WHERE action = 'loan_type_updated'"
                        )
                    )
                    .mappings()
                    .all()
                )
                assert {row["entity_uuid"] for row in audits} == {personal, business}
                entry = next(row for row in audits if row["entity_uuid"] == personal)
                assert entry["actor_uuid"] is None and entry["line"] == "loans"
                assert entry["detail"]["form_version"] == 5
                assert entry["detail"]["previous_form_version"] == 4
                assert entry["detail"]["previous_form"] == seeded["personal-loan"]
                assert "work_experience_months" in entry["detail"]["field_keys"]

                # An application on a version this migration published blocks
                # the downgrade, and nothing is restored.
                sync_connection.execute(
                    text(
                        "INSERT INTO loan_applications (loan_type_id, form_version) VALUES (:id, 5)"
                    ),
                    {"id": personal},
                )
                savepoint = sync_connection.begin_nested()
                with pytest.raises(RuntimeError, match=r"personal-loan v5: 1"):
                    migration.downgrade()
                savepoint.rollback()
                assert _product(sync_connection, personal)["form_version"] == 5
                sync_connection.execute(text("DELETE FROM loan_applications"))

                # An Admin save after the migration wins over the downgrade.
                sync_connection.execute(
                    text("UPDATE loan_types SET form_version = 3 WHERE id = :id"),
                    {"id": business},
                )
                admin_saved = _product(sync_connection, business)
                migration.downgrade()
                assert _product(sync_connection, personal) == {
                    "form_version": 4,
                    "custom_fields": seeded["personal-loan"],
                }
                assert _product(sync_connection, business) == admin_saved

                # A second downgrade finds nothing left to restore; upgrading
                # again publishes the same form again.
                migration.downgrade()
                assert _product(sync_connection, personal)["form_version"] == 4
                migration.upgrade()
                assert _product(sync_connection, personal)["form_version"] == 5
                migration.downgrade()
                assert _product(sync_connection, personal)["form_version"] == 4

        await connection.run_sync(verify)
        await db.rollback()


# ---------------------------------------------------------------------------
# The published forms at head
# ---------------------------------------------------------------------------


async def _published(client: AsyncClient, token: str) -> dict[str, dict]:
    response = await client.get(
        "/api/v1/loans/loan-types", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200, response.text
    return {product["name"]: product for product in response.json()["loan_types"]}


@pytest.mark.asyncio
async def test_published_loan_forms_carry_the_round_6_fields(client: AsyncClient) -> None:
    token, _ = await full_registration(client, lines=["loans"])
    products = await _published(client, token)

    personal = products["personal-loan"]
    assert personal["form_version"] >= 2
    fields = _fields(personal["form_schema"])
    assert fields["date_of_birth"]["required"] is False
    months = fields["work_experience_months"]
    assert (months["min_value"], months["max_value"], months["beside_previous"]) == (0, 11, True)
    assert months["required"] is fields["work_experience_years"]["required"] is True
    assert fields["work_experience_years"]["label"] == "Total Work Experience (Years)"

    for name in ("business-loan", "equipment-financing", "project-funding", "od-and-dod"):
        if name in products:
            label = _fields(products[name]["form_schema"])["business_constitution"]["label"]
            assert label == "Type of Ownership", name

    # Card and insurance enquiries are not loan application forms.
    card = _fields(products["credit-cards"]["form_schema"])
    assert card["date_of_birth"]["required"] is True


@pytest.mark.asyncio
async def test_a_client_applies_without_a_date_of_birth(client: AsyncClient) -> None:
    token, _ = await full_registration(client, lines=["loans"])
    headers = {"Authorization": f"Bearer {token}"}
    payload = await loan_application_payload(client, token)
    del payload["answers"]["date_of_birth"]

    response = await client.post("/api/v1/loans/applications", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    created = response.json()
    assert "date_of_birth" not in created["form_answers"]
    assert created["form_answers"]["work_experience_years"] == "5"
    assert created["form_answers"]["work_experience_months"] == "6"
    assert created["form_version"] == payload["form_version"]
    snapshot = _fields(created["form_schema_snapshot"])
    assert snapshot["work_experience_months"]["max_value"] == 11


@pytest.mark.asyncio
async def test_answer_errors_are_placed_under_their_inputs(client: AsyncClient) -> None:
    token, _ = await full_registration(client, lines=["loans"])
    headers = {"Authorization": f"Bearer {token}"}
    payload = await loan_application_payload(client, token)
    payload["answers"].update(
        work_experience_months="12",
        date_of_birth=date(date.today().year - 16, 6, 1).isoformat(),
    )

    response = await client.post("/api/v1/loans/applications", headers=headers, json=payload)
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == [
        {
            "loc": ["body", "answers", "date_of_birth"],
            "msg": "Date of Birth must correspond to an age between 18 and 100.",
            "type": "value_error",
        },
        {
            "loc": ["body", "answers", "work_experience_months"],
            "msg": "Total Work Experience (Months) must be between 0 and 11.",
            "type": "value_error",
        },
    ]
    # Nothing was created or attached to a lead for the refused submission.
    listed = await client.get("/api/v1/loans/applications", headers=headers)
    assert listed.json()["applications"] == []


@pytest.mark.asyncio
async def test_admin_form_bounds_and_layout_are_validated(client: AsyncClient) -> None:
    admin = await _admin_headers(client)
    form = {
        "sections": [
            {
                "key": "work",
                "title": "Work",
                "fields": [
                    _field("work_experience_years", "integer", required=True),
                    _field(
                        "work_experience_months",
                        "integer",
                        min_value=0,
                        max_value=11,
                        beside_previous=True,
                    ),
                    _field("requested_amount", "currency", required=True),
                ],
            }
        ]
    }
    created = await client.post(
        "/api/v1/admin/loan-types",
        headers=admin,
        json={"label": f"Bounds {uuid.uuid4().hex[:8]}", "category": "loan", "form_schema": form},
    )
    assert created.status_code == 201, created.text
    saved = _fields(created.json()["form_schema"])["work_experience_months"]
    assert (saved["min_value"], saved["max_value"], saved["beside_previous"]) == (0, 11, True)
    path = f"/api/v1/admin/loan-types/{created.json()['id']}"
    try:
        for broken in (
            {"min_value": 1, "input_type": "text"},
            {"min_value": 12},
        ):
            bad = copy.deepcopy(form)
            bad["sections"][0]["fields"][1].update(broken)
            refused = await client.patch(path, headers=admin, json={"form_schema": bad})
            assert refused.status_code == 422, refused.text
        first = copy.deepcopy(form)
        first["sections"][0]["fields"][0]["beside_previous"] = True
        refused = await client.patch(path, headers=admin, json={"form_schema": first})
        assert refused.status_code == 422, refused.text
    finally:
        await client.patch(path, headers=admin, json={"active": False})
