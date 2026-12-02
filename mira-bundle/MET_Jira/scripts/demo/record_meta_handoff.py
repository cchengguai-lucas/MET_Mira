from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from scripts.demo.seed_competition_sandbox import LOCK, MANIFEST, ROOT

PREFIX = "mira-bundle/MET_Jira/docs/deliver/"
PHASES = {
    "A": ("1B", "01-prd-architecture.md"),
    "B": ("2", "02-backend-handoff.md"),
    "C": ("3", "03-frontend-handoff.md"),
    "D": ("4", "04-qa-delivery-report.md"),
}
PHASE_ONE = "2cbe741f2e78ee53929fea4f69ae529bcb6b1ded"
STATIC_ONLY = "仅静态核对，未运行应用、数据库、Mock、测试、构建或 Mermaid 渲染"
HEX = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")


def _git(repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_NO_LAZY_FETCH"] = "1"
    result = subprocess.run(
        ["git", "--no-replace-objects", "-c", "protocol.allow=never", "-C", str(repo), *args],
        env=env,
        capture_output=True,
        timeout=10,
        check=False,
    )
    if result.returncode:
        raise ValueError("Git handoff provenance could not be verified")
    return result.stdout


def _commit(repo, ref):
    return (
        _git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    )


def _blob(repo, commit, path):
    ref = f"{commit}:{path}"
    if _git(repo, "cat-file", "-t", ref).strip() != b"blob":
        raise ValueError("Delivery document is not a Git blob")
    if not 0 < int(_git(repo, "cat-file", "-s", ref)) <= 1_048_576:
        raise ValueError("Delivery document is empty or too large")
    return _git(repo, "cat-file", "blob", ref)


def _facts(role, blob):
    text = blob.decode("utf-8")
    if role == "A":
        if "1B" not in text or STATIC_ONLY not in text:
            raise ValueError("A must be the committed 1B design with static-only verification")
        return [
            {"check": "runtime", "status": "not_run", "summary": STATIC_ONLY},
            {
                "check": "static-contract",
                "status": "passed",
                "summary": "交付文档记录了静态契约核对。",
            },
        ]
    blocks = re.findall(r"^```json meta-test-facts\s*\n(.*?)^```\s*$", text, re.M | re.S)
    if len(blocks) != 1:
        raise ValueError("Each B/C/D document must declare one meta-test-facts block")
    facts = json.loads(blocks[0])
    if not isinstance(facts, list) or not 0 < len(facts) <= 24:
        raise ValueError("Invalid declared test facts")
    for fact in facts:
        if (
            not isinstance(fact, dict)
            or set(fact) != {"check", "status", "summary"}
            or not isinstance(fact["check"], str)
            or not isinstance(fact["summary"], str)
            or fact["status"] not in ("passed", "failed", "not_run")
        ):
            raise ValueError("Invalid declared test fact")
    if len({fact["check"] for fact in facts}) != len(facts):
        raise ValueError("Duplicate declared test facts")
    return sorted(facts, key=lambda fact: fact["check"])


def build_payloads(repo, contest_ref, commits, *, phase_one=PHASE_ONE):
    if not contest_ref.startswith(("refs/heads/", "refs/tags/")):
        raise ValueError("Specify a full local contest ref under refs/heads or refs/tags")
    _git(repo, "show-ref", "--verify", "--", contest_ref)
    tip = _commit(repo, contest_ref)
    baseline = _commit(repo, "refs/tags/baseline-pre-comp")
    if len(commits) != 4 or any(
        not HEX.fullmatch(sha) or _commit(repo, sha) != sha for sha in (*commits, phase_one)
    ):
        raise ValueError("Expected four full commit object IDs")
    _git(repo, "merge-base", "--is-ancestor", baseline, phase_one)
    previous = phase_one
    prior_blob = _blob(repo, previous, PREFIX + PHASES["A"][1])
    rows = []
    for (role, (phase, filename)), commit in zip(PHASES.items(), commits, strict=True):
        if commit in (baseline, previous):
            raise ValueError("Each handoff requires a new ordered commit")
        _git(repo, "merge-base", "--is-ancestor", previous, commit)
        _git(repo, "merge-base", "--is-ancestor", commit, tip)
        path = PREFIX + filename
        changed = _git(
            repo, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", commit
        )
        paths = changed.rstrip(b"\0").split(b"\0")
        if path.encode() not in paths or (role == "A" and paths != [path.encode()]):
            raise ValueError("The handoff commit must introduce its designated evidence")
        blob = _blob(repo, commit, path)
        if role == "A" and blob == prior_blob:
            raise ValueError("Stage 1A is not Stage 1B evidence")
        rows.append(
            {
                "kind": "build",
                "phase": phase,
                "role": role,
                "path": path,
                "commit_sha": commit,
                "upstream_commit_sha": previous,
                "document_sha256": hashlib.sha256(blob).hexdigest(),
                "upstream_document_sha256": hashlib.sha256(prior_blob).hexdigest(),
                "test_facts": _facts(role, blob),
            }
        )
        prior_blob, previous = blob, commit
    return rows


def append_handoffs(db, project, operator, rows):
    from sqlalchemy import select

    from backend.models import DeliveryLedgerEntry
    from backend.services import ledger

    if len(rows) != 4 or [row.get("role") for row in rows] != list(PHASES):
        raise ValueError("Expected one complete A→D evidence set")
    if not all(ledger._meta_valid(row) for row in rows):
        raise ValueError("Invalid evidence payload")
    ledger.lock_project_write(db, project.id)
    existing = db.scalars(
        select(DeliveryLedgerEntry)
        .where(*ledger.partition(project), DeliveryLedgerEntry.event_type == "meta_agent_handoff")
        .order_by(DeliveryLedgerEntry.seq)
    ).all()
    if existing:
        if [entry.payload_json for entry in existing] == rows:
            return 0
        raise ValueError("Existing Meta-DELIVER evidence conflicts with this import")
    for row in rows:
        ledger.append(db, project, "meta_agent_handoff", row, actor_name=operator)
    return len(rows)


def _private(path):
    info = path.stat()
    if path.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Expected a private operator-owned synthetic sandbox path")


def _import_sandbox(sandbox, password, rows):
    from sqlalchemy import URL, create_engine, select
    from sqlalchemy.orm import Session

    from backend.models import Project, User
    from backend.security import verify_password
    from backend.services import ledger

    target = sandbox.resolve(strict=True)
    _private(target)
    if not target.is_dir() or not target.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError("Expected a synthetic sandbox under the system temp directory")
    fd = os.open(target / LOCK, os.O_RDWR | os.O_NOFOLLOW)
    with os.fdopen(fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = target / MANIFEST
        _private(manifest)
        metadata = json.loads(manifest.read_bytes())
        database = Path(metadata["database"])
        if (
            metadata["project_key"] != "DELIVER"
            or database.name != "mira.sqlite3"
            or database.parent.parent != target
            or not database.parent.name.startswith("mira-run-")
        ):
            raise ValueError("Manifest is not for the competition sandbox")
        _private(database.parent)
        if database.is_symlink() or not database.is_file() or database.stat().st_uid != os.getuid():
            raise ValueError("Invalid sandbox database")
        engine = create_engine(URL.create("sqlite", database=str(database)))
        try:
            with Session(engine) as db, db.begin():
                actor = db.scalar(select(User).where(User.username == "admin"))
                if (
                    actor is None
                    or not actor.enabled
                    or not actor.is_admin
                    or not verify_password(password, actor.password_hash)
                ):
                    raise ValueError("Synthetic operator authorization failed")
                project = db.scalar(select(Project).where(Project.key == "DELIVER"))
                if project is None or project.archived or project.name != "Mira 赛事演示（合成）":
                    raise ValueError("Not the seeded synthetic project")
                count = append_handoffs(db, project, actor.display_name, rows)
                verified = ledger.verify(db, project)
                if not verified["valid"]:
                    raise ValueError("Ledger verification failed; nothing was imported")
            return {"imported": count, "ledger": verified}
        finally:
            engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Record committed A–D evidence in a local sandbox")
    parser.add_argument("--sandbox-dir", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--contest-ref", required=True)
    parser.add_argument("commits", nargs=4, metavar="SHA")
    args = parser.parse_args()
    password = os.environ.get("MIRA_SANDBOX_PASSWORD", "")
    if len(password) < 8 or os.path.lexists(ROOT / ".env") or Path.cwd().resolve() != ROOT:
        parser.error("Use a source-only copy with no .env and a synthetic sandbox password")
    try:
        rows = build_payloads(args.repo, args.contest_ref, args.commits)
        result = _import_sandbox(args.sandbox_dir, password, rows)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        parser.exit(1, "Meta-DELIVER import refused; check provenance and sandbox authorization.\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
