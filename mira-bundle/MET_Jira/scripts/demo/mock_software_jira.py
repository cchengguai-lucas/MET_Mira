from __future__ import annotations

import argparse
import hmac
import os
import re
from datetime import date, datetime, timedelta, timezone
from threading import Lock
from typing import Annotated, Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator

HOST = "127.0.0.1"
PORT = 18787
KEY = re.compile(r"SWJIRA-[1-9][0-9]{0,8}")
PositiveInt = Annotated[StrictInt, Field(gt=0)]

PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>模拟软件 Jira 控制台</title>
<style>
body{font:1rem system-ui;margin:2rem auto;padding:0 1rem;max-width:42rem;color:#19253a}
button,input{font:inherit;padding:.5rem;margin:.25rem} pre{white-space:pre-wrap}
</style>
<h1>模拟软件 Jira 控制台</h1><p>仅本机合成数据。此处改期不会修改 Mira 的计划或基线。</p>
<label for="key">演示访问密钥</label><input type="password" id="key" autocomplete="off">
<button id="open">读取状态</button>
<pre id="rows"></pre><p id="message" role="status"></p>
<button id="ready" disabled>待上机验证</button><button id="later" disabled>截止日 +3 天</button>
<button id="reset" disabled>重置模拟单</button>
<script>
'use strict';
const el = id => document.getElementById(id);
let key = '', state = null;
const selected = () => state?.issues.find(row => row.key === 'SWJIRA-2048');
async function request(path, body) {
  const response = await fetch(path, {
    method: body ? 'POST' : 'GET', cache: 'no-store',
    headers: {'X-Api-Key': key, ...(body ? {'Content-Type': 'application/json'} : {})},
    ...(body ? {body: JSON.stringify(body)} : {})
  });
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.detail), {status: response.status});
  return data;
}
function render() {
  el('rows').textContent = state?.issues.map(row =>
    `${row.key}　${row.status}　截止：${row.due_date ?? '未设置'}`).join('\\n') ?? '';
  const row = selected();
  el('ready').disabled = !row || row.status === '待上机验证';
  el('later').disabled = !row?.due_date || row.due_date > '9999-12-28';
  el('reset').disabled = !state;
}
async function doAction(action) {
  ['open','ready','later','reset'].forEach(name => el(name).disabled = true);
  try {
    await action();
    state = await request('/api/mock/issues');
    el('message').textContent = '已刷新';
  } catch (err) {
    state = null;
    el('message').textContent = err.message;
    if (err.status === 409) {
      try { state = await request('/api/mock/issues'); } catch (_) { state = null; }
    }
  } finally {
    el('open').disabled = false;
    render();
  }
}
el('open').onclick = () => {
  if (el('key').value) { key = el('key').value; el('key').value = ''; }
  doAction(async () => {});
};
const update = (row, fields) => request('/api/mock/issues/SWJIRA-2048', {
  expected_generation: row.generation, expected_version: row.version, ...fields
});
el('ready').onclick = () => {
  const row = selected();
  doAction(() => update(row, {status:'待上机验证'}));
};
el('later').onclick = () => {
  const row = selected(), due = new Date(row.due_date + 'T00:00:00Z');
  due.setUTCDate(due.getUTCDate() + 3);
  doAction(() => update(row, {due_date: due.toISOString().slice(0, 10)}));
};
el('reset').onclick = () => doAction(() => request('/api/mock/reset', {
  expected_generation: state.generation
}));
</script></html>
"""


class Reset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_generation: PositiveInt


class IssuePatch(Reset):
    expected_version: PositiveInt
    status: Literal["开发中", "待上机验证"] | None = None
    due_date: StrictStr | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value is None:
            raise ValueError("Status cannot be null")
        return value

    @field_validator("due_date")
    @classmethod
    def validate_date(cls, value):
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Expected an ISO date")
        return value


def _error(status, code, message):
    return JSONResponse(
        {"detail": message, "code": code}, status_code=status, headers={"Cache-Control": "no-store"}
    )


def create_app(token: str, *, port: int = PORT, day: date | None = None) -> FastAPI:
    if not token:
        raise ValueError("Mock Jira requires an explicitly supplied access key")
    initial_day = day or datetime.now(timezone.utc).date()
    host = f"{HOST}:{port}"
    origin = f"http://{host}"
    lock = Lock()
    generation = 1

    def initial():
        return {
            f"SWJIRA-{number}": {
                "assignee": "演示软件工程师",
                "tester": "演示测试人",
                "status": "开发中",
                "due_date": (initial_day + timedelta(days=offset)).isoformat(),
                "version": 1,
            }
            for number, offset in ((2048, 2), (2099, 6), (2100, 9))
        }

    issues = initial()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def check(request: Request, call_next):
        if (
            request.headers.get("host") != host
            or request.headers.get("sec-fetch-site") == "cross-site"
            or request.headers.get("origin") not in (None, origin)
        ):
            return _error(403, "MOCK_FORBIDDEN", "仅允许本机控制台访问")
        if request.url.path != "/" or request.method != "GET":
            supplied = request.headers.getlist("x-api-key")
            if not supplied:
                return _error(401, "MOCK_AUTH_REQUIRED", "请先输入演示访问密钥")
            if len(supplied) != 1 or not hmac.compare_digest(supplied[0].encode(), token.encode()):
                return _error(403, "MOCK_FORBIDDEN", "演示访问密钥无效")
            if (
                request.method == "POST"
                and request.headers.get("content-type", "").split(";")[0].lower()
                != "application/json"
            ):
                return _error(422, "INVALID_REQUEST", "只接受 JSON 请求")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_request, _error_obj):
        return _error(422, "INVALID_REQUEST", "请求格式无效")

    def all_issues():
        return {
            "generation": generation,
            "issues": [
                {**issues[key], "key": key, "generation": generation} for key in sorted(issues)
            ],
        }

    @app.get("/", response_class=HTMLResponse)
    def console():
        return PAGE

    @app.get("/api/jira/relay")
    def relay(request: Request):
        refs = request.query_params.getlist("key")
        key = refs[0].strip().upper() if len(refs) == 1 else ""
        if not KEY.fullmatch(key) or set(request.query_params) != {"key"}:
            return _error(422, "INVALID_REQUEST", "软件 Jira 单号无效")
        with lock:
            record = issues.get(key)
            if record is None:
                return _error(404, "MOCK_ISSUE_NOT_FOUND", "模拟软件单不存在")
            return {field: value for field, value in record.items() if field != "version"}

    @app.get("/api/mock/issues")
    def list_issues():
        with lock:
            return all_issues()

    @app.post("/api/mock/issues/{key}")
    def update_issue(key: str, body: IssuePatch):
        key = key.strip().upper()
        changes = body.model_dump(
            exclude_unset=True, exclude={"expected_version", "expected_generation"}
        )
        if not KEY.fullmatch(key) or not changes:
            return _error(422, "INVALID_REQUEST", "没有可应用的模拟变更")
        with lock:
            record = issues.get(key)
            if record is None:
                return _error(404, "MOCK_ISSUE_NOT_FOUND", "模拟软件单不存在")
            if body.expected_generation != generation or body.expected_version != record["version"]:
                return _error(409, "STALE_MOCK_WRITE", "模拟单已变化，请刷新后再试")
            if any(record[k] != v for k, v in changes.items()):
                record.update(changes)
                record["version"] += 1
            return {**record, "key": key, "generation": generation}

    @app.post("/api/mock/reset")
    def reset(body: Reset):
        nonlocal generation, issues
        with lock:
            if body.expected_generation != generation:
                return _error(409, "STALE_MOCK_WRITE", "模拟单已变化，请刷新后再试")
            generation += 1
            issues = initial()
            return all_issues()

    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="仅本机合成 Mock Jira")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    token = os.environ.get("MIRA_MOCK_JIRA_TOKEN", "")
    if not token or not 1 <= args.port <= 65535:
        parser.error("请注入 MIRA_MOCK_JIRA_TOKEN 并指定有效端口")
    uvicorn.run(
        create_app(token, port=args.port), host=HOST, port=args.port, workers=1, access_log=False
    )


if __name__ == "__main__":
    main()
