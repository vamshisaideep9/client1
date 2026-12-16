"""Round 6 loan application form fields: optional DOB, experience in years and
months, and "Type of Ownership".

Revision ID: f239a2b3c4e7
Revises: f238a2b3c4e6

Client feedback round 6 (S10): "In loan application forms: change the DOB from
required to optional. The total work experience should be in years and
months." and "In business loan application forms: change the 'business
constitution' label to 'Type of ownership'."

Data only: no table, column, grant or policy changes, so no rls-exempt marker
is needed.

New form versions
-----------------
Every loan product (``category = 'loan'``, active or not) whose saved form
needs a change gets a new form version, the way an Admin save makes one:
``custom_fields`` is replaced and ``form_version`` goes up by one. Submitted
applications keep their own ``form_version``, ``form_schema_snapshot`` and
answers; the upgrade never reads or writes them. Card and insurance forms are
not loan application forms and stay as they are.

Fields are matched by key, so an Admin-made loan product with the same keys
gets the same change, and every other Admin choice on the form stays:

* ``date_of_birth``: ``required`` becomes false. When a date is given, the
  18-100 age check still applies.
* ``work_experience_years``: ``work_experience_months`` is added right after
  it, "Total Work Experience (Months)", a whole number from 0 to 11
  (``min_value``/``max_value``) shown beside the years (``beside_previous``),
  required and conditional exactly like the years field. A form that already
  has a months field, or whose section or form is full, gets none.
* ``business_constitution``: the label becomes "Type of Ownership". The key and
  options stay, so stored answers still read.

``co_applicant_date_of_birth`` and ``authorized_representative_date_of_birth``
are not the applicant's date of birth and stay as they are.

Each changed product gets a ``loan_type_updated`` audit entry with no actor
(the audit log shows it as platform automation), like f220e5a7b9c2. The entry
also keeps the previous form and version, which is what the downgrade
restores.

Downgrade
---------
Refuses while any application or enquiry was submitted on a version this
migration published: restoring the previous version would let the next Admin
save reuse that version number for a different form. Otherwise each product
still on the published version gets its previous form and version back (also
audited). A product an Admin has saved since keeps the Admin's version.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f239a2b3c4e7"
down_revision: str | Sequence[str] | None = "f238a2b3c4e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DOB_KEY = "date_of_birth"
YEARS_KEY = "work_experience_years"
MONTHS_KEY = "work_experience_months"
CONSTITUTION_KEY = "business_constitution"
OWNERSHIP_LABEL = "Type of Ownership"
MONTHS_LABEL = "Total Work Experience (Months)"

# The schema's limits (app/schemas/financial_products.py), frozen here.
_MAX_FIELDS_PER_SECTION = 30
_MAX_FIELDS_PER_FORM = 100
_FULL_ROW_INPUTS = frozenset({"textarea", "multi_select"})


def _months_field(years: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": MONTHS_KEY,
        "label": MONTHS_LABEL,
        "input_type": "integer",
        "required": years.get("required", True),
        "options": [],
        "placeholder": None,
        "help_text": None,
        "condition": copy.deepcopy(years.get("condition")),
        "min_value": 0,
        "max_value": 11,
        "beside_previous": True,
    }


def _can_take_months(fields: list[dict[str, Any]], index: int, form_size: int) -> bool:
    """Months can sit beside the years field without breaking the form's
    limits or an existing row (two fields share a row at most)."""
    years = fields[index]
    following = fields[index + 1] if index + 1 < len(fields) else None
    return (
        years.get("input_type") == "integer"
        and not years.get("beside_previous", False)
        and not (following or {}).get("beside_previous", False)
        and len(fields) < _MAX_FIELDS_PER_SECTION
        and form_size < _MAX_FIELDS_PER_FORM
    )


def upgrade_form(form: dict[str, Any]) -> dict[str, Any] | None:
    """The round 6 version of a saved loan form, or None when it needs no
    change. Pure, and idempotent: an upgraded form needs no change."""
    updated = copy.deepcopy(form)
    sections = updated.get("sections") or []
    keys = {field.get("key") for section in sections for field in section.get("fields") or []}
    form_size = sum(len(section.get("fields") or []) for section in sections)
    changed = False
    for section in sections:
        fields = section.get("fields") or []
        index = 0
        while index < len(fields):
            field = fields[index]
            key = field.get("key")
            if key == DOB_KEY and field.get("required", True):
                field["required"] = False
                changed = True
            elif key == CONSTITUTION_KEY and field.get("label") != OWNERSHIP_LABEL:
                field["label"] = OWNERSHIP_LABEL
                changed = True
            elif (
                key == YEARS_KEY
                and MONTHS_KEY not in keys
                and _can_take_months(fields, index, form_size)
            ):
                fields.insert(index + 1, _months_field(field))
                keys.add(MONTHS_KEY)
                form_size += 1
                changed = True
                index += 1
            index += 1
    return updated if changed else None


def _field_keys(form: dict[str, Any]) -> list[str]:
    return [
        field.get("key")
        for section in form.get("sections") or []
        for field in section.get("fields") or []
    ]


_AUDIT = sa.text(
    """
    INSERT INTO audit_log (id, action, entity_type, entity_uuid, business_line, detail, created_at)
    VALUES (gen_random_uuid(), 'loan_type_updated', 'loan_type', :product_id, 'loans', :detail,
            clock_timestamp())
    """
).bindparams(sa.bindparam("detail", type_=postgresql.JSONB))

_PUBLISH = sa.text(
    """
    UPDATE loan_types
    SET custom_fields = :form, form_version = :version, updated_at = now()
    WHERE id = :product_id
    """
).bindparams(sa.bindparam("form", type_=postgresql.JSONB))


def upgrade() -> None:
    bind = op.get_bind()
    products = (
        bind.execute(
            sa.text(
                """
                SELECT id, form_version, custom_fields
                FROM loan_types
                WHERE category = 'loan' AND custom_fields IS NOT NULL
                ORDER BY display_order, name
                FOR UPDATE
                """
            ).columns(
                sa.column("id", postgresql.UUID(as_uuid=True)),
                sa.column("form_version", sa.Integer()),
                sa.column("custom_fields", postgresql.JSONB()),
            )
        )
        .mappings()
        .all()
    )
    for product in products:
        previous = product["custom_fields"]
        form = upgrade_form(previous)
        if form is None:
            continue
        version = product["form_version"] + 1
        bind.execute(_PUBLISH, {"product_id": product["id"], "form": form, "version": version})
        bind.execute(
            _AUDIT,
            {
                "product_id": product["id"],
                "detail": {
                    "changed": ["field_keys", "form_version"],
                    "form_version": version,
                    "field_keys": _field_keys(form),
                    "reason": "Round 6 loan form fields published by a database migration",
                    "migration": revision,
                    "direction": "upgrade",
                    "previous_form_version": product["form_version"],
                    "previous_form": previous,
                },
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    # The latest entry of this migration per product: an upgrade not yet
    # reverted, or a downgrade that already restored it.
    entries = (
        bind.execute(
            sa.text(
                """
                SELECT DISTINCT ON (entity_uuid) entity_uuid, detail
                FROM audit_log
                WHERE action = 'loan_type_updated'
                  AND entity_type = 'loan_type'
                  AND detail ->> 'migration' = :migration
                ORDER BY entity_uuid, created_at DESC
                """
            ).columns(
                sa.column("entity_uuid", postgresql.UUID(as_uuid=True)),
                sa.column("detail", postgresql.JSONB()),
            ),
            {"migration": revision},
        )
        .mappings()
        .all()
    )
    restores: list[tuple[Any, dict[str, Any]]] = []
    submitted: list[str] = []
    for entry in entries:
        detail = entry["detail"]
        if detail.get("direction") != "upgrade":
            continue
        product = (
            bind.execute(
                sa.text("SELECT name, form_version FROM loan_types WHERE id = :id FOR UPDATE"),
                {"id": entry["entity_uuid"]},
            )
            .mappings()
            .one_or_none()
        )
        if product is None or product["form_version"] != detail["form_version"]:
            # Deleted, or an Admin has published a later version: keep it.
            continue
        count = bind.scalar(
            sa.text(
                """
                SELECT (SELECT count(*) FROM loan_applications
                        WHERE loan_type_id = :id AND form_version = :version)
                     + (SELECT count(*) FROM financial_service_enquiries
                        WHERE product_id = :id AND form_version = :version)
                """
            ),
            {"id": entry["entity_uuid"], "version": detail["form_version"]},
        )
        if count:
            submitted.append(f"{product['name']} v{detail['form_version']}: {count}")
        restores.append((entry["entity_uuid"], detail))
    if submitted:
        raise RuntimeError(
            "Refusing to downgrade f239a2b3c4e7: applications were submitted on the loan form "
            f"versions it published ({', '.join(submitted)}). Their form snapshots need those "
            "version numbers to stay unique; keep this revision."
        )
    for product_id, detail in restores:
        previous = detail["previous_form"]
        bind.execute(
            _PUBLISH,
            {
                "product_id": product_id,
                "form": previous,
                "version": detail["previous_form_version"],
            },
        )
        bind.execute(
            _AUDIT,
            {
                "product_id": product_id,
                "detail": {
                    "changed": ["field_keys", "form_version"],
                    "form_version": detail["previous_form_version"],
                    "field_keys": _field_keys(previous),
                    "reason": "Round 6 loan form fields reverted by a database migration",
                    "migration": revision,
                    "direction": "downgrade",
                },
            },
        )
