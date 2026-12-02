from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient


def test_mock_relay_versions_readiness_and_reset():
    from scripts.demo.mock_software_jira import create_app

    client = TestClient(
        create_app("synthetic-test", day=date(2030, 1, 1)), base_url="http://127.0.0.1:18787"
    )
    h = {"X-Api-Key": "synthetic-test"}
    relay = "/api/jira/relay?key=SWJIRA-2048"
    assert client.get(relay).status_code == 401
    assert client.get(relay, headers=h).json()["status"] == "开发中"
    row = client.get("/api/mock/issues", headers=h).json()["issues"][0]
    body = {
        "status": "待上机验证",
        "expected_generation": row["generation"],
        "expected_version": row["version"],
    }
    url = "/api/mock/issues/SWJIRA-2048"
    assert (
        client.post(url, headers={**h, "Origin": "http://example.invalid"}, json=body).status_code
        == 403
    )
    assert client.post(url, headers=h, json=body).json()["status"] == "待上机验证"
    assert client.post(url, headers=h, json=body).status_code == 409
    assert client.get(relay, headers=h).json() == {
        "status": "待上机验证",
        "assignee": "演示软件工程师",
        "tester": "演示测试人",
        "due_date": "2030-01-03",
    }
    response = client.post(
        "/api/mock/reset", headers=h, json={"expected_generation": row["generation"]}
    )
    assert response.json()["generation"] == row["generation"] + 1
    assert client.get(relay, headers=h).json()["status"] == "开发中"
