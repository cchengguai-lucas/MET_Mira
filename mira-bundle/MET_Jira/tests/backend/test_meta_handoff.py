import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

PREFIX = Path("mira-bundle/MET_Jira/docs/deliver")
FILES = (
    "01-prd-architecture.md",
    "02-backend-handoff.md",
    "03-frontend-handoff.md",
    "04-qa-delivery-report.md",
)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args]).strip().decode()


@pytest.fixture
def history(tmp_path):
    git(tmp_path, "init", "-b", "contest")
    root = tmp_path / PREFIX
    root.mkdir(parents=True)

    def commit(file, text):
        (root / file).write_bytes(text)
        git(tmp_path, "add", str(PREFIX / file))
        tree = git(tmp_path, "write-tree")
        parent = ["-p", ancestry[-1]] if ancestry else []
        sha = git(
            tmp_path,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@invalid",
            "commit-tree",
            tree,
            *parent,
            "-m",
            file,
        )
        git(tmp_path, "update-ref", "HEAD", sha)
        ancestry.append(sha)
        return sha

    ancestry = []

    initial = commit(FILES[0], b"Phase 1A\n")
    git(tmp_path, "tag", "baseline-pre-comp")
    a = "1B 仅静态核对，未运行应用、数据库、Mock、测试、构建或 Mermaid 渲染。\n".encode()
    commits = [commit(FILES[0], a)]
    evidence = (
        b'```json meta-test-facts\n'
        b'[{"check":"suite","status":"not_run","summary":"Not executed"}]\n```\n'
    )
    commits.extend(commit(name, evidence) for name in FILES[1:])
    (root / FILES[0]).write_bytes(b"Uncommitted bytes\n")
    return tmp_path, initial, tuple(commits), a


@pytest.fixture
def sandbox(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.db import Base
    from backend.models import Project, User
    from backend.security import hash_password

    password = "synthetic-pass"
    target = tmp_path / "sandbox"
    target.mkdir()
    target.chmod(0o700)
    run = target / "mira-run-fixture"
    run.mkdir()
    run.chmod(0o700)
    database = run / "mira.sqlite3"
    engine = create_engine(f"sqlite:///{database}")
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        db.add(
            User(
                username="admin",
                display_name="Synthetic Admin",
                password_hash=hash_password(password),
                enabled=True,
                is_admin=True,
            )
        )
        db.add(Project(key="DELIVER", name="Mira 赛事演示（合成）"))
    engine.dispose()
    manifest = target / "mira-competition.json"
    manifest.write_text(
        json.dumps(
            {
                "project_key": "DELIVER",
                "cases": {},
                "mock_generation": 1,
                "ledger": {},
                "metrics": {},
                "database": str(database),
                "data_dir": str(run / "runtime"),
                "mock_url": "http://127.0.0.1:1",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    manifest.chmod(0o600)
    lock = target / ".mira-competition.lock"
    lock.write_text("", encoding="utf-8")
    lock.chmod(0o600)
    return target, password


def test_import_sandbox_appends_handoffs_and_verifies_ledger(history, sandbox):
    from scripts.demo.record_meta_handoff import _import_sandbox, build_payloads

    repo, initial, commits, _ = history
    rows = build_payloads(repo, "refs/heads/contest", commits, phase_one=initial)
    target, password = sandbox
    result = _import_sandbox(target, password, rows)
    assert result["imported"] == 4
    assert result["ledger"]["valid"] is True
    assert result["ledger"]["total"] == 4


def test_import_sandbox_refuses_a_held_sandbox_lock(history, sandbox):
    from scripts.demo.record_meta_handoff import _import_sandbox, build_payloads
    from scripts.demo.seed_competition_sandbox import lock_nonblocking

    repo, initial, commits, _ = history
    rows = build_payloads(repo, "refs/heads/contest", commits, phase_one=initial)
    target, password = sandbox
    fd = os.open(target / ".mira-competition.lock", os.O_RDWR)
    with os.fdopen(fd, "r+") as held:
        lock_nonblocking(held)
        with pytest.raises(OSError):
            _import_sandbox(target, password, rows)


def test_meta_reads_only_ordered_committed_blobs(history):
    from scripts.demo.record_meta_handoff import build_payloads

    repo, initial, commits, a = history
    rows = build_payloads(repo, "refs/heads/contest", commits, phase_one=initial)
    assert [row["role"] for row in rows] == ["A", "B", "C", "D"]
    assert rows[0]["document_sha256"] == hashlib.sha256(a).hexdigest()
    assert rows[1]["upstream_document_sha256"] == rows[0]["document_sha256"]
    assert rows[3]["test_facts"][0]["status"] == "not_run"
    with pytest.raises(ValueError):
        build_payloads(
            repo,
            "refs/heads/contest",
            (commits[0], commits[2], *commits[1:2], commits[3]),
            phase_one=initial,
        )
    with pytest.raises(ValueError):
        build_payloads(repo, "refs/heads/contest", (initial, *commits[1:]), phase_one=initial)


def test_meta_append_is_idempotent_and_rejects_conflicting_facts(admin, history):
    from sqlalchemy import select

    from backend.db import session_factory
    from backend.models import Project
    from backend.services import ledger
    from scripts.demo.record_meta_handoff import append_handoffs, build_payloads

    repo, initial, commits, _ = history
    rows = build_payloads(repo, "refs/heads/contest", commits, phase_one=initial)
    with session_factory()() as db:
        project = db.scalar(select(Project).where(Project.key == "ELEC"))
        assert append_handoffs(db, project, "Fixture Operator", rows) == 4
        db.commit()
        assert append_handoffs(db, project, "Fixture Operator", rows) == 0
        db.commit()
        rows[3]["test_facts"][0]["status"] = "failed"
        with pytest.raises(ValueError):
            append_handoffs(db, project, "Fixture Operator", rows)
        db.rollback()
        result = ledger.verify(db, project)
        assert result["valid"] and result["total"] == 4
