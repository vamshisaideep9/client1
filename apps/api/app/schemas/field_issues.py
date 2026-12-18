"""Validation issues located at a request field.

A cross-field rule (an end date before the start date, a budget cap below a
prize) belongs to one field, but a Pydantic model validator can only report
it against the whole model. Rules that need the whole object therefore
return ``FieldIssue``s, and the router answers with the same 422 shape
FastAPI uses for request validation, so clients map each message to the
input it belongs to::

    {"detail": [{"loc": ["body", "ends_on"], "msg": "...", "type": "value_error"}]}

A model validator can raise ``located_errors``, which Pydantic reports at those
fields. The submitted value is never echoed back.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal, NamedTuple

from fastapi import HTTPException, status
from pydantic import ValidationError
from pydantic_core import InitErrorDetails, PydanticCustomError

Loc = tuple[str | int, ...]
Source = Literal["body", "path"]


class FieldIssue(NamedTuple):
    """One rule failure: the field path inside the request body (or the name of
    a path parameter), and the message for the person who filled it in."""

    loc: Loc
    message: str


def unique_issues(issues: Iterable[FieldIssue]) -> list[FieldIssue]:
    """Drop repeats of the same message at the same field, keeping order."""
    return list(dict.fromkeys(issues))


def validation_detail(issues: Iterable[FieldIssue], *, source: Source = "body") -> list[dict]:
    return [
        {"loc": [source, *issue.loc], "msg": issue.message, "type": "value_error"}
        for issue in unique_issues(issues)
    ]


def field_issues_error(issues: Iterable[FieldIssue], *, source: Source = "body") -> HTTPException:
    """A 422 carrying every issue at its request field."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=validation_detail(issues, source=source),
    )


def located_errors(issues: Iterable[FieldIssue]) -> ValidationError:
    """The error a ``model_validator`` raises for a cross-field rule.

    A plain ``ValueError`` there is reported against the whole model. Pydantic
    keeps the locations of a nested ``ValidationError``, so each message reaches
    the field it belongs to, relative to the model that raised it."""
    return ValidationError.from_exception_data(
        "field issues",
        [
            InitErrorDetails(
                type=PydanticCustomError("value_error", issue.message), loc=issue.loc, input=None
            )
            for issue in unique_issues(issues)
        ],
    )
