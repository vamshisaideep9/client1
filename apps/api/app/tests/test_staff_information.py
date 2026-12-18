from datetime import date

import pytest
from pydantic import ValidationError

from app.db import session as database
from app.models.profile import StaffRole
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.schemas.payroll_components import StatutoryProfileInput
from app.schemas.staff_information import StaffPersonalDetails, completed_years
from app.tests.contest_support import as_role, headers, seed_staff, token_for

PATH = "/api/v1/finance/me/profile"
NOMINEE = {
    "name": "Example Nominee",
    "date_of_birth": "2000-04-03",
    "relationship": "brother",
    "gender": "male",
}


def test_employee_fields_and_nominee_validation():
    assert completed_years(date(2000, 4, 3), date(2026, 4, 2)) == 25
    assert completed_years(date(2000, 4, 3), date(2026, 4, 3)) == 26
    assert StatutoryProfileInput(aadhaar_last_four="0123").aadhaar_last_four == "0123"
    with pytest.raises(ValidationError):
        StatutoryProfileInput(aadhaar_last_four="123456789012")
    for bad in (
        {"staff_profile_uuid": "other"},
        {"uan": "100200300400"},
        {"nominee": {**NOMINEE, "date_of_birth": "2100-01-01"}},
        {"nominee": {**NOMINEE, "relationship": "friend"}},
        {"mobile": "abc"},
        {"personal_email": "invalid"},
    ):
        with pytest.raises(ValidationError):
            StaffPersonalDetails(version=0, **bad)


@pytest.mark.asyncio
async def test_own_profile_lifecycle_and_isolation(client):
    user, staff = await seed_staff(StaffRole.EMPLOYEE, business_line="both")
    other_user, other = await seed_staff(StaffRole.TELECALLER, business_line="real_estate")
    admin_user, admin = await seed_staff(StaffRole.ADMIN)
    _, manager = await seed_staff(StaffRole.SUB_ADMIN, first_name="Demo")
    async with database.AsyncSessionLocal() as db, db.begin():
        team = StaffTeam(
            name="Loan team",
            business_line="loans",
            member_role="employee",
            manager_staff_profile_uuid=manager.id,
        )
        db.add(team)
        await db.flush()
        db.add(
            StaffTeamMember(staff_profile_uuid=staff.id, team_uuid=team.id, business_line="loans")
        )
    auth = headers(token_for(user, "employee", business_line="both", staff_profile=staff))
    other_auth = headers(
        token_for(other_user, "telecaller", business_line="real_estate", staff_profile=other)
    )
    admin_auth = headers(token_for(admin_user, "admin", staff_profile=admin, platform_scope="true"))
    res = await client.get(PATH, headers=auth)
    assert res.status_code == 200, res.text
    initial = res.json()
    assert initial["statutory"]["staff_code"] == staff.staff_code
    assert [d["department"] for d in initial["departments"]] == ["loans", "real_estate"]
    assert initial["departments"][0]["team"] == "Loan team"
    assert initial["departments"][0]["manager"].startswith("Demo ")
    assert initial["departments"][1]["team"] is None
    assert initial["date_of_joining"] is None and initial["personal"]["version"] == 0
    assert "no-store" in res.headers["cache-control"]
    body = {
        "version": 0,
        "marital_status": "married",
        "marriage_date": "2012-05-21",
        "personal_email": "staff@example.org",
        "mobile": "+919000000000",
        "nominee": NOMINEE,
    }
    future = {**body, "marriage_date": "2100-01-01", "nominee": None}
    refused = await client.put(PATH, headers=auth, json=future)
    assert refused.status_code == 422, refused.text
    assert [issue["loc"] for issue in refused.json()["detail"]] == [["body", "marriage_date"]]
    unborn = {**body, "nominee": {**NOMINEE, "date_of_birth": "2100-01-01"}}
    refused = await client.put(PATH, headers=auth, json=unborn)
    assert refused.status_code == 422, refused.text
    assert [issue["loc"] for issue in refused.json()["detail"]] == [
        ["body", "nominee", "date_of_birth"]
    ]
    res = await client.put(PATH, headers=auth, json=body)
    assert res.status_code == 200, res.text
    saved = res.json()["personal"]
    assert saved["nominee"] == NOMINEE and saved["marriage_date"] == body["marriage_date"]
    assert (await client.get(PATH, headers=auth)).json()["personal"] == saved
    assert (await client.put(PATH, headers=auth, json=body)).status_code == 409
    assert (await client.get(PATH, headers=other_auth)).json()["personal"]["nominee"] is None
    assert (
        await client.put(PATH, headers=other_auth, json={**body, "staff_id": str(staff.id)})
    ).status_code == 422
    assert (await client.get(PATH, headers=admin_auth)).status_code == 403
    with pytest.raises(Exception, match="permission denied"):
        await as_role(
            "SELECT nominee FROM staff_personal_details",
            user_uuid=user.id,
            role="employee",
            business_line="loans",
            staff_profile_uuid=staff.id,
        )
    res = await client.put(
        PATH, headers=auth, json={**saved, "marital_status": "single", "nominee": None}
    )
    assert res.status_code == 200
    assert res.json()["personal"]["marriage_date"] is None
    assert res.json()["nominee_age"] is None
