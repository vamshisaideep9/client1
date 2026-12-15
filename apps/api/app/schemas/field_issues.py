"""Validation issues located at a request field.

A cross-field rule (an end date before the start date, a budget cap below a
prize) belongs to one field, but a Pydantic model validator can only report
it against the whole model. Rules that need the whole object therefore
return ``FieldIssue``s, and the router answers with the same 422 shape
FastAPI uses for request validation, so clients map each message to the
input it belongs to::

    {"detail": [{"loc": ["body", "ends_on"], "msg": "...", "type": "value_error"}]}

The submitted value is never echoed back.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from fastapi import HTTPException, status

Loc = tuple[str | int, ...]


class FieldIssue(NamedTuple):
    """One rule failure: the field path inside the request body, and the
    message for the person who filled it in."""

    loc: Loc
    message: str


def unique_issues(issues: Iterable[FieldIssue]) -> list[FieldIssue]:
    """Drop repeats of the same message at the same field, keeping order."""
    return list(dict.fromkeys(issues))


def validation_detail(issues: Iterable[FieldIssue]) -> list[dict]:
    return [
        {"loc": ["body", *issue.loc], "msg": issue.message, "type": "value_error"}
        for issue in unique_issues(issues)
    ]


def field_issues_error(issues: Iterable[FieldIssue]) -> HTTPException:
    """A 422 carrying every issue at its request field."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=validation_detail(issues)
    )
