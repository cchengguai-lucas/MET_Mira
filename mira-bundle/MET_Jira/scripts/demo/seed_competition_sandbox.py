from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import stat
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

if os.name == "posix":
    import fcntl as _fcntl

    _msvcrt = None
else:  # pragma: no cover - exercised on Windows only
    _fcntl = None
    import msvcrt as _msvcrt

IS_POSIX = _fcntl is not None
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "mira-competition.json"
LOCK = ".mira-competition.lock"
# Demo for I2-L1: PATCH this note onto an issue in 方案讨论 and submit. The
# request must return 409 scheme_conflict before the note enters sign-off.
CONTRADICTORY_SCHEME_SAMPLE = (
    "主站输出按 24V NPN 设计，现场备用通道却要求 PNP 逻辑；"
    "串口波特率 9600，另一路仪表波特率 115200。"
)


def mock_origin(value):
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", value)
    if not match or int(match[1]) > 65535:
        raise ValueError("Mock URL must be an explicit http://127.0.0.1:<port> origin")
    return value


def lock_nonblocking(handle, *, posix=None):
    if posix is None:
        posix = IS_POSIX
    if posix:
        _fcntl.flock(handle.fileno(), _fcntl.LOCK_EX | _fcntl.LOCK_NB)
    else:
        handle.seek(0)
        _msvcrt.locking(handle.fileno(), _msvcrt.LK_NBLCK, 1)


def resolve_temp_path(path):
    candidate = Path(path)
    info = candidate.lstat()
    if stat.S_ISLNK(info.st_mode):
        raise ValueError("Path must not be a symlink")
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise ValueError("Path must be a regular file or directory")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError("Path must stay under the system temp directory")
    return resolved


def require_private_path(path, *, posix=None, mode_check=True):
    if posix is None:
        posix = IS_POSIX
    resolved = resolve_temp_path(path)
    if posix:
        info = resolved.stat()
        if info.st_uid != os.getuid() or (mode_check and info.st_mode & 0o077):
            raise ValueError("Path must be operator owned with mode 0700")
    return resolved


def _request(client, method, route, payload=None):
    if payload is None:
        response = client.request(method, route)
    else:
        response = client.request(method, route, json=payload)
    if not response.is_success:
        raise RuntimeError(f"{method} {route}: HTTP {response.status_code}")
    return response.json()


def _mock_reset(mock):
    initial = _request(mock, "GET", "/api/mock/issues")
    expected = {"SWJIRA-2048", "SWJIRA-2099", "SWJIRA-2100"}
    if set(row.get("key") for row in initial["issues"]) != expected:
        raise RuntimeError("Not the competition Mock Jira dataset")
    return _request(mock, "POST", "/api/mock/reset", {"expected_generation": initial["generation"]})


def _seed(client, mock, password):
    project = "DELIVER"
    path = f"/api/projects/{project}"
    actor = _request(client, "POST", "/api/auth/login", {"username": "admin", "password": password})
    admin_id = actor["user"]["id"]
    today = datetime.now(UTC).date()

    def day(delta):
        return (today + timedelta(days=delta)).isoformat()

    _request(
        client,
        "POST",
        "/api/projects",
        {
            "key": project,
            "name": "Mira 赛事演示（合成）",
            "profile": "electrical",
            "work_mode": "delivery",
            "visibility": "members",
            "plan_start_date": day(0),
            "target_date": day(20),
        },
    )
    users, roles = (
        {},
        {
            "electrical": "electrical",
            "process": "process",
            "tester": "tester",
            "software": "member",
        },
    )
    for name, role in roles.items():
        users[name] = _request(
            client,
            "POST",
            "/api/admin/users",
            {
                "username": f"demo.{name}",
                "display_name": f"合成演示 {name}",
                "password": password,
            },
        )["id"]
        _request(client, "POST", f"{path}/members", {"user_id": users[name], "role": role})
    statuses = {row["name"]: row["id"] for row in _request(client, "GET", path)["statuses"]}
    cases = {}

    def create(case, title, due, jira=None):
        body = {
            "project": project,
            "type": "requirement" if jira else "task",
            "title": title,
            "description": "本地合成交付演示，不含企业数据。",
            "planned_start_date": day(0),
            "due_date": day(due),
            "assignee_id": users["electrical"],
            "tester_id": users["tester"],
            "labels": ["competition-synthetic"],
        }
        if jira:
            body.update(
                involves_software=True,
                software_jira_key=jira,
                software_owner_id=users["software"],
                update_scope=["合成联调接口"],
                verify_method="本地合成上机验证",
                verify_criteria="结果稳定",
            )
        key = _request(client, "POST", "/api/issues", body)["key"]
        cases[str(case)] = key
        return key

    def patch(key, **body):
        return _request(client, "PATCH", f"/api/issues/{key}", body)

    def signed(key, *, final_vote):
        patch(key, status_id=statuses["方案讨论"])
        patch(key, scheme_note="合成接口保留现有数据映射和本地联调步骤。")
        patch(key, scheme_action="submit")
        for role, vote in [
            ("electrical", "electrical_scheme_ok"),
            ("process", "process_scheme_ok"),
            ("software", "software_scheme_ok"),
        ]:
            if role == "software" and not final_vote:
                continue
            _request(
                client,
                "POST",
                "/api/auth/login",
                {"username": f"demo.{role}", "password": password},
            )
            try:
                patch(key, **{vote: True})
            finally:
                _request(
                    client, "POST", "/api/auth/login", {"username": "admin", "password": password}
                )

    case1 = create(1, "[脱敏示例] 晶圆传输机械手定位接口方案（待软件签核）", 7, "SWJIRA-2099")
    signed(case1, final_vote=False)
    case2 = create(2, "[脱敏示例] 工艺腔室 PLC/上位机通信协议变更（已签待复议）", 10, "SWJIRA-2100")
    signed(case2, final_vote=True)
    case3 = create(3, "[脱敏示例] 运动控制卡与主控软件上机联调转测", 4, "SWJIRA-2048")
    signed(case3, final_vote=True)
    patch(case3, status_id=statuses["研发中"])
    mock_row = next(
        row
        for row in _request(mock, "GET", "/api/mock/issues")["issues"]
        if row["key"] == "SWJIRA-2048"
    )
    _request(
        mock,
        "POST",
        "/api/mock/issues/SWJIRA-2048",
        {
            "status": "待上机验证",
            "expected_version": mock_row["version"],
            "expected_generation": mock_row["generation"],
        },
    )
    _request(client, "POST", f"/api/issues/{case3}/software-jira/refresh")
    patch(case3, status_id=statuses["开发完成"])
    regenerated = _mock_reset(mock)
    _request(client, "POST", f"/api/issues/{case3}/software-jira/refresh")
    patch(case3, software_ready=False)
    case4 = create(4, "[脱敏示例] 光源驱动模块需求起草与上游软件排期依赖", 6)
    case5 = create(5, "[脱敏示例] 真空阀联锁测试未通过返工与交期影响", 9)
    for before, after in ((case3, case4), (case4, case5)):
        _request(
            client,
            "POST",
            f"/api/issues/{before}/links",
            {"target_key": after, "link_type": "blocks"},
        )
    _request(client, "POST", f"{path}/schedule-baseline", {"note": "初版合成计划"})
    patch(case3, due_date=day(11))
    analysis = _request(client, "POST", f"{path}/schedule/analysis")
    suggestion = next((row for row in analysis["suggestions"] if row["key"] == case4), None)
    if not suggestion or not suggestion["suggested_due"]:
        raise RuntimeError("Missing expected downstream schedule suggestion")
    applied = _request(
        client,
        "POST",
        f"{path}/schedule/cascade/apply",
        {
            "analysis_token": analysis["analysis_token"],
            "items": [
                {
                    "key": case4,
                    "due_date": suggestion["suggested_due"],
                    "expected_lock_version": suggestion["expected_lock_version"],
                }
            ],
            "note": "合成 PM 确认一次下游排期顺延",
        },
    )
    if applied["count"] != 1:
        raise RuntimeError("Expected exactly one downstream schedule change")

    from backend.db import session_factory
    from backend.models import User
    from backend.services import agent_tools

    with session_factory()() as db:
        admin = db.get(User, admin_id)
        for key, decision in ((case4, "confirm"), (case5, "reject")):
            action = agent_tools.propose(
                agent_tools.AgentContext(db, admin, project, actor_id=admin_id),
                "add_comment",
                {"key": key, "body": "合成交付跟进。"},
            )
            _request(client, "POST", f"/api/agent/actions/{action.id}/{decision}")
    return {
        "project_key": project,
        "cases": cases,
        "mock_generation": regenerated["generation"],
        "ledger": _request(client, "GET", f"{path}/ledger/verify"),
        "metrics": _request(client, "GET", f"{path}/delivery-metrics"),
    }


def _configure(run, origin, token, password):
    for key in tuple(os.environ):
        if (
            key.startswith(("METJIRA_", "LDAP_"))
            or key == "ENABLE_LDAP"
            or key.upper().endswith("_PROXY")
        ):
            del os.environ[key]
    os.environ.update(
        {
            "METJIRA_DATABASE_URL": f"sqlite:///{run / 'mira.sqlite3'}",
            "METJIRA_DATA_DIR": str(run / "runtime"),
            "METJIRA_PRESENCE_ROOT": str(run / "presence"),
            "METJIRA_DEPLOY_ENV": "staging",
            "METJIRA_AUTH_MODE": "local",
            "ENABLE_LDAP": "false",
            "METJIRA_ADMIN_PASSWORD": password,
            "METJIRA_LLM_ENABLED": "false",
            "METJIRA_SCHEDULER": "false",
            "METJIRA_SEED_SAMPLE_PROJECT": "false",
            "METJIRA_SOFTWARE_JIRA_URL": origin,
            "METJIRA_SOFTWARE_JIRA_TOKEN": token,
            "METJIRA_METROLOGY_XP_TOKEN": "",
            "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost",
        }
    )


def main():
    parser = argparse.ArgumentParser(description="Seed an isolated local Mira competition sandbox")
    parser.add_argument("--reset", action="store_true", required=True)
    parser.add_argument("--sandbox-dir", type=Path, required=True)
    parser.add_argument("--mock-url", required=True)
    args = parser.parse_args()
    token = os.environ.get("MIRA_MOCK_JIRA_TOKEN", "")
    password = os.environ.get("MIRA_SANDBOX_PASSWORD", "")
    if not token or len(password) < 8:
        parser.error("Set synthetic MIRA_MOCK_JIRA_TOKEN and MIRA_SANDBOX_PASSWORD (8+ characters)")
    if os.path.lexists(ROOT / ".env") or Path.cwd().resolve() != ROOT:
        parser.error("Run from a source-only project copy with no .env")
    try:
        origin = mock_origin(args.mock_url)
        target = require_private_path(args.sandbox_dir)
        if not target.is_dir():
            raise ValueError(
                "Sandbox must be an existing private directory under the system temp directory"
            )
        if any(
            p.name not in {MANIFEST, LOCK} and not p.name.startswith("mira-run-")
            for p in target.iterdir()
        ):
            raise ValueError("Sandbox directory contains unrelated entries")
        fd = os.open(
            target / LOCK,
            os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as lock:
            lock_nonblocking(lock)
            run = Path(tempfile.mkdtemp(dir=target, prefix="mira-run-"))
            _configure(run, origin, token, password)
            from fastapi.testclient import TestClient

            from backend.main import create_app

            with (
                httpx.Client(
                    base_url=origin,
                    headers={"X-Api-Key": token},
                    timeout=4,
                    trust_env=False,
                    follow_redirects=False,
                ) as mock,
                TestClient(create_app()) as client,
            ):
                _mock_reset(mock)
                manifest = _seed(client, mock, password)
            manifest.update(
                database=str(run / "mira.sqlite3"), data_dir=str(run / "runtime"), mock_url=origin
            )
            temporary = target / f"mira-run-{secrets.token_hex(8)}-manifest"
            manifest_fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(manifest_fd, "w", encoding="utf-8") as output:
                json.dump(manifest, output, ensure_ascii=False, indent=2)
            temporary.replace(target / MANIFEST)
            print(json.dumps(manifest, ensure_ascii=False))
    except (ValueError, RuntimeError, OSError, httpx.HTTPError, KeyError) as error:
        parser.exit(
            1,
            "Sandbox reset incomplete; no new manifest published. "
            f"Retry with same directory. {error}\n",
        )


if __name__ == "__main__":
    main()
