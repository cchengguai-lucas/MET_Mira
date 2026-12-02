from test_software_readiness import VERIFY, _confirm_scheme, _ids, _issue, _to


def test_sync_confirmation_cannot_upgrade_a_partial_preview(admin, monkeypatch):
    from backend.services import software_jira

    class Relay:
        status = "待上机验证"

        def fetch(self, key):
            assert key == "SWJIRA-2048"
            return {"status": self.status, "due_date": "2099-11-30"}

    relay = Relay()
    monkeypatch.setattr(software_jira, "client_from_settings", lambda: relay)
    ids = _ids(admin)
    actor = admin.get("/api/auth/me").json()["user"]["id"]
    issue = _issue(
        admin,
        involves_software=True,
        software_owner_id=actor,
        tester_id=actor,
        software_jira_key="SWJIRA-2048",
        verify_method=VERIFY["verify_method"],
    )
    key = issue["key"]
    _to(admin, key, "方案讨论", "研发中", "开发完成", ids=ids)
    route = f"/api/issues/{key}/delivery-loop/advance"
    action = {"action": "sync_software_and_handoff"}
    preview = admin.post(route, json={**action, "dry_run": True}).json()
    assert preview["preview_intent"] == "sync_only", preview
    assert preview["receipt"]["gate_verdict"]["allowed"] is True
    confirm = {**action, "dry_run": False, "receipt_token": preview["receipt_token"]}
    relay.status = "开发中"
    changed = admin.post(route, json=confirm)
    assert changed.status_code == 409 and changed.json()["code"] == "world_state_drifted"
    relay.status = "待上机验证"
    result = admin.post(route, json=confirm)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["outcome"] == "partial"
    assert body["resulting_status_id"] == ids["开发完成"]
    assert body["effects"]["software_ready_changed"] is True
    assert body["effects"]["status_changed"] is False
    from hashlib import sha256

    from backend.services.canonical import cjson

    entries = admin.get("/api/projects/ELEC/ledger").json()["entries"]
    denied = next(row for row in entries if row["event_type"] == "gate_denied")
    assert denied["payload_json"]["receipt_digest"] == sha256(cjson(preview["receipt"])).hexdigest()
    assert admin.patch(f"/api/issues/{key}", json={"verify_criteria": "稳定"}).status_code == 200
    preview = admin.post(route, json={**action, "dry_run": True}).json()
    assert preview["preview_intent"] == "full", preview
    confirmed = admin.post(
        route, json={**confirm, "receipt_token": preview["receipt_token"]}
    ).json()
    assert confirmed["resulting_status_id"] == ids["测试中"], confirmed
    ledger = admin.get("/api/projects/ELEC/ledger").json()
    assert [x["event_type"] for x in ledger["entries"]][:2] == [
        "handoff_advanced",
        "software_snapshot_synced",
    ]


def test_hardware_advance_requires_receipt_and_moves_one_step(admin):
    ids = _ids(admin)
    actor = admin.get("/api/auth/me").json()["user"]["id"]
    issue = _issue(admin, involves_software=False, tester_id=actor, **VERIFY)
    key = issue["key"]
    _to(admin, key, "方案讨论", ids=ids)
    _confirm_scheme(admin, key)
    route = f"/api/issues/{key}/delivery-loop"
    panel = admin.get(route).json()
    assert panel["stages"][1]["status"] == "ready"
    assert len(panel["stages"]) == 4
    body = {"action": "advance_status", "dry_run": False}
    assert admin.post(f"{route}/advance", json=body).json()["code"] == "receipt_required"
    malformed = admin.post(f"{route}/advance", json={**body, "receipt_token": "invalid"})
    assert malformed.status_code == 409
    assert malformed.json()["code"] == "world_state_drifted"
    preview = admin.post(f"{route}/advance", json={**body, "dry_run": True}).json()
    assert preview["outcome"] == "preview"
    assert preview["preview"]["would_transition"] is True
    assert admin.get(route).json() == panel
    confirm = {
        **body,
        "receipt_token": preview["receipt_token"],
        "expected_version": preview["issue_version"],
    }
    response = admin.post(f"{route}/advance", json=confirm)
    assert response.status_code == 200, response.text
    assert response.json()["resulting_status_id"] == ids["研发中"]
    assert response.json()["delivery_loop"]["stages"][1]["status"] == "done"
    assert admin.post(f"{route}/advance", json=confirm).status_code == 409
    metrics = admin.get("/api/projects/ELEC/delivery-metrics").json()
    assert metrics["avg_handoff_hours"]["details"]["scheme_to_development"]["denominator"] == 1
    assert metrics["ai_adoption"]["rate"] is None
