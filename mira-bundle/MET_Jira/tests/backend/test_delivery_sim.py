from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest


def test_calendar_counts_backwards_and_refuses_exhausted_exception_days():
    from backend.services import schedule_cascade as schedule

    friday, monday = date(2026, 12, 4), date(2026, 12, 7)
    saturday = friday + timedelta(days=1)
    ordinary = (set(range(5)), set(), set())
    assert schedule._workday_distance(friday, monday, ordinary) == 1
    assert schedule._workday_distance(monday, friday, ordinary) == -1
    exceptions = (set(range(5)), {monday}, {saturday})
    assert schedule._add_workdays(friday, 1, exceptions) == saturday
    with pytest.raises(ValueError):
        schedule._add_workdays(friday, 2, (set(), set(), {saturday}))


def test_schedule_simulation_changes_only_forecast(admin):
    due = datetime.now(timezone.utc).date() + timedelta(days=30)
    made = admin.post("/api/issues", json={
        "project": "ELEC", "title": "反事实交期测试", "due_date": due.isoformat(),
    })
    assert made.status_code == 200, made.text
    issue = made.json()
    response = admin.post("/api/projects/ELEC/simulate-schedule", json={
        "issue_key": issue["key"], "shift_days": 3,
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scope"] == "visible_project_graph"
    assert result["due_before"] == due.isoformat()
    assert result["due_after"] == (due + timedelta(days=3)).isoformat()
    assert "analysis_token" not in result
    current = admin.get(f"/api/issues/{issue['key']}").json()
    assert current["due_date"] == issue["due_date"]
    assert current["lock_version"] == issue["lock_version"]
    assert admin.get("/api/projects/ELEC/ledger/verify").json()["total"] == 0


def test_schedule_simulation_rejects_ambiguous_request_shape(admin):
    response = admin.post("/api/projects/ELEC/simulate-schedule", json={
        "issue_key": "ELEC-1", "software_jira_key": "SWJIRA-2048", "shift_days": 3,
    })
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "INVALID_REQUEST"
