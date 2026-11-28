#!/usr/bin/env python3
"""Local development & competition showcase seeder.

Builds a full realistic Mira workspace on the local ``development`` database:
1. Publishes latest built-in department templates and demo org hierarchy.
2. Creates multi-role loginable demo accounts (password ``Demo123!``).
3. Runs the 8-week showcase simulation for ELEC / MECH / PROD (delivery mode),
   complete with sprints, approvals, gates, SLA, blocking chains, immutable
   schedule baseline v1, and 2 delayed upstream tasks per project.
4. Creates an ongoing-mode project (SUPP) to contrast delivery vs ongoing modes.
5. Creates dedicated, clearly labeled showcase issues ([演示Case 1]..[演示Case 5])
   in ELEC covering scheme gates, LLM substantive change review, software readiness
   gate, AI polish, and defect rework/SLA alerts.
6. Populates ``admin``'s My Work page, watched activity, and notification centre.

Usage:
    .venv/bin/python scripts/demo/seed_local_cases.py --reset
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import seed_demo  # noqa: E402
import seed_my_work  # noqa: E402
from sqlalchemy import delete, func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.db import session_factory  # noqa: E402
from backend.models import (  # noqa: E402
    Issue,
    IssueLink,
    OrgUnit,
    Project,
    ProjectMember,
    ProjectScheduleBaseline,
    User,
)
from backend.routers.projects import create_project  # noqa: E402
from backend.schemas import ProjectIn  # noqa: E402
from backend.security import hash_password  # noqa: E402
from backend.services import workflow  # noqa: E402
from backend.services.issues import add_comment, create_issue, watch  # noqa: E402

DEMO_PASSWORD = "Demo123!"
ONGOING_KEY = "SUPP"

# (username, display_name, title, org_path, email)
NAMED_USERS: list[tuple[str, str, str, str, str]] = [
    ("pm.chen", "陈明（PM）", "硬件交付项目经理", "MET / Electrical Engineering", "pm.chen@demo.local"),
    ("elec.wang", "王工（电气）", "高级电气工程师", "MET / Electrical Engineering", "elec.wang@demo.local"),
    ("proc.lin", "林工（工艺）", "工艺研发工程师", "MET / CVD / Process R&D", "proc.lin@demo.local"),
    ("sw.zhao", "赵工（软件）", "上位机软件负责人", "MET / Software / Development", "sw.zhao@demo.local"),
    ("qa.zhou", "周工（测试）", "系统验证测试工程师", "MET / Lab", "qa.zhou@demo.local"),
    ("mech.li", "李工（机械）", "机械结构工程师", "MET / CVD / Mechanical Engineering", "mech.li@demo.local"),
    ("prod.sun", "孙工（生产）", "生产计划主管", "MET / Manufacture / Planning", "prod.sun@demo.local"),
]


def ensure_local_dev_env() -> None:
    settings = get_settings()
    if settings.deploy_env != "development":
        sys.exit(
            f"Refusing to run local demo seeder in METJIRA_DEPLOY_ENV={settings.deploy_env!r} "
            "(only 'development' is allowed)."
        )


def ensure_named_users(db: Session) -> dict[str, User]:
    units = {u.path: u for u in db.scalars(select(OrgUnit))}
    pw_hash = hash_password(DEMO_PASSWORD)
    result: dict[str, User] = {}
    for username, display_name, title, org_path, email in NAMED_USERS:
        user = db.scalar(select(User).where(User.username == username))
        unit = units.get(org_path)
        if user is None:
            user = User(
                username=username,
                display_name=display_name,
                title=title,
                email=email,
                department=unit.name if unit else None,
                org_unit_id=unit.id if unit else None,
                auth_source="local",
                password_hash=pw_hash,
                enabled=True,
                is_admin=False,
            )
            db.add(user)
            db.flush()
        else:
            user.display_name = display_name
            user.title = title
            user.email = email
            user.org_unit_id = unit.id if unit else user.org_unit_id
            user.department = unit.name if unit else user.department
            user.password_hash = pw_hash
            user.enabled = True
        result[username] = user
    db.commit()
    return result


def ensure_role(db: Session, project_id: int, user_id: int, role: str) -> None:
    exists = db.scalar(
        select(ProjectMember.id).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
            ProjectMember.role == role,
        )
    )
    if not exists:
        db.add(ProjectMember(project_id=project_id, user_id=user_id, role=role))


def ensure_elec_demo_roles(db: Session, elec: Project, admin: User, users: dict[str, User]) -> None:
    role_map = [
        (admin, "admin"),
        (admin, "electrical"),
        (admin, "process"),
        (admin, "tester"),
        (users["pm.chen"], "admin"),
        (users["pm.chen"], "electrical"),
        (users["elec.wang"], "electrical"),
        (users["proc.lin"], "process"),
        (users["proc.lin"], "requester"),
        (users["sw.zhao"], "member"),
        (users["qa.zhou"], "tester"),
    ]
    for u, role in role_map:
        ensure_role(db, elec.id, u.id, role)
    db.commit()


def create_ongoing_project(
    db: Session, admin: User, users: dict[str, User], *, reset: bool
) -> Project:
    existing = db.scalar(select(Project).where(Project.key == ONGOING_KEY))
    if existing is not None and reset:
        db.execute(delete(Issue).where(Issue.project_id == existing.id))
        db.execute(delete(Project).where(Project.id == existing.id))
        db.commit()
        existing = None
    if existing is not None:
        return existing

    create_project(
        ProjectIn(
            key=ONGOING_KEY,
            name="产线持续运维（演示）",
            description="持续运维模式（ongoing）对照项目：无固定交付目标日与排期基线，保留完整问题处理与 SLA 跟踪。",
            lead_id=users["pm.chen"].id,
            color="#5e5ce6",
            with_machines=True,
            profile="electrical",
            work_mode="ongoing",
        ),
        admin,
        db,
    )
    project = db.scalar(select(Project).where(Project.key == ONGOING_KEY))
    assert project is not None
    for u, role in [
        (admin, "admin"),
        (users["elec.wang"], "electrical"),
        (users["qa.zhou"], "tester"),
        (users["proc.lin"], "requester"),
        (users["sw.zhao"], "member"),
    ]:
        ensure_role(db, project.id, u.id, role)
    db.commit()

    statuses = {s.name: s for s in workflow.project_statuses(db, project.id)}
    samples = [
        ("bug", "洁净室 3# 机台真空泵通讯偶发闪断排查", "研发中", "high", users["elec.wang"], 2),
        ("task", "例行点检：Q4 电气安全互锁继电器抽检", "待评估", "medium", users["elec.wang"], 7),
        ("requirement", "新增产线能耗日报自动汇总导出", "方案讨论", "medium", users["sw.zhao"], 10),
        ("bug", "HMI 历史报警导出 CSV 中文乱码", "测试中", "high", users["elec.wang"], 1),
        ("task", "备件库 24V 开关电源安全库存补齐", "已完成", "low", users["prod.sun"], -2),
        ("bug", "冷却水流量开关误报复核", "测试中", "medium", users["elec.wang"], 3),
    ]
    for itype, title, st_name, prio, assignee, due_offset in samples:
        issue = create_issue(
            db,
            project,
            admin,
            {
                "type": itype,
                "title": title,
                "description": f"持续运维示例单：{title}（用于对照 ongoing 模式与 delivery 模式差异）。",
                "priority": prio,
                "assignee_id": assignee.id,
                "tester_id": users["qa.zhou"].id,
                "due_date": seed_demo.TODAY + timedelta(days=due_offset),
                "labels": ["持续运维", "演示Case"],
            },
        )
        if st_name in statuses:
            issue.status_id = statuses[st_name].id
        db.commit()
    return project


def create_showcase_cases(
    db: Session, elec: Project, admin: User, users: dict[str, User]
) -> list[tuple[str, str, str]]:
    """Create 5 labeled spotlight demo cases in ELEC."""
    statuses = {s.name: s for s in workflow.project_statuses(db, elec.id)}
    created: list[tuple[str, str, str]] = []

    def make_case(payload: dict[str, Any], target_status: str, patch: dict[str, Any]) -> Issue:
        issue = create_issue(db, elec, users["proc.lin"], payload)
        if target_status in statuses:
            issue.status_id = statuses[target_status].id
        for k, v in patch.items():
            setattr(issue, k, v)
        db.commit()
        db.refresh(issue)
        seed_demo.restamp_sla(issue, elec)
        db.commit()
        return issue

    # Case 1: Scheme gate blocked (2/3 signed, waiting for software sign-off)
    c1_note = (
        "1. 硬件侧：在 PM-C 射频电源输入端新增双路过压监测模块（阈值 48.5V，响应 < 30ms），接入安全 PLC DI-14/15；\n"
        "2. 工艺侧：过压触发后执行柔和降功率并保持腔体真空阀互锁，避免晶圆报废；\n"
        "3. 软件侧：上位机新增告警码 E-RF-409 及波形快照保存接口。"
    )
    c1 = make_case(
        {
            "type": "requirement",
            "title": "[演示Case 1] PM-C 射频电源过压保护升级（三方会签待软件确认）",
            "description": (
                "【背景】产线反馈 PM-C 腔体在工艺峰值切换时偶发电源瞬态过压，需建立硬软件联动保护。\n\n"
                "【演示路径】当前处于「方案讨论」，电气（王工）与工艺（林工）已确认，**软件（赵工）尚未确认**。\n"
                "1) 尝试直接推进到「研发中」→ 会被三方方案门禁拦截；\n"
                "2) 切换账号 `sw.zhao`（或 admin）勾选软件确认「是」→ 门禁放行，可进入「研发中」。"
            ),
            "priority": "highest",
            "assignee_id": users["elec.wang"].id,
            "tester_id": users["qa.zhou"].id,
            "due_date": seed_demo.TODAY + timedelta(days=9),
            "labels": ["演示Case", "三方会签", "安全"],
            "project_name": "Orion 产线升级",
        },
        "方案讨论",
        {
            "involves_software": True,
            "software_owner_id": users["sw.zhao"].id,
            "software_jira_key": "SWJIRA-2099",
            "update_scope": "PM-C 射频电源柜 + 安全 PLC 程序 + 上位机告警模块",
            "verify_method": "模拟过压信号注入测试 + 72 小时稳定性运行",
            "verify_criteria": "过压保护响应 < 30ms，上位机正确记录 E-RF-409，无误触发",
            "scheme_note": c1_note,
            "scheme_confirmed_note": c1_note,
            "scheme_locked": True,
            "electrical_scheme_ok": True,
            "electrical_scheme_by_id": users["elec.wang"].id,
            "process_scheme_ok": True,
            "process_scheme_by_id": users["proc.lin"].id,
            "software_scheme_ok": None,
            "software_scheme_by_id": None,
        },
    )
    add_comment(db, c1, users["elec.wang"], "电气硬件保护阈值和接线点位已核对完成，已勾选确认。")
    add_comment(db, c1, users["proc.lin"], "工艺侧确认柔和降功率策略不会影响当前配方良率，已确认。")
    add_comment(db, c1, users["pm.chen"], "@sw.zhao 请确认上位机告警码 E-RF-409 接口后点击软件确认，即可放行进入研发。")
    watch(db, c1.id, admin.id)
    created.append((c1.key, "Case 1：三方方案会签门禁（缺软件签核拦截）", c1.title))

    # Case 2: All 3 signed & locked -> edit scheme to test LLM substantive change reset
    c2_note = (
        "1. 互锁架构：采用单路 24V 机械继电器硬接线互锁，响应阈值 150ms；\n"
        "2. 通讯方式：沿用现有 Modbus-RTU 周期轮询（500ms），不改动上位机通讯协议；\n"
        "3. 复位逻辑：机台本地旋钮手动复位，不新增远程复位指令。"
    )
    c2 = make_case(
        {
            "type": "requirement",
            "title": "[演示Case 2] EFEM 真空互锁控制改造（三方已锁定，测AI实质变更重签）",
            "description": (
                "【背景】针对 EFEM 腔体门阀真空互锁做可靠性改造。\n\n"
                "【演示路径】当前三方（电气/工艺/软件）均已签核锁定。\n"
                "1) 点击「解锁方案」；\n"
                "2) 仅修正标点/措辞再提交 → 大模型识别为非实质修改，保留已签核状态；\n"
                "3) 改为核心技术变更（如“改用双通道安全 PLC 冗余互锁，响应阈值 50ms，协议升级为 EtherCAT 并新增远程复位指令”）再提交 → "
                "触发本地 `qwen2.5:14b` 判定为实质变更，自动清空三方签核并写入审计日志。"
            ),
            "priority": "high",
            "assignee_id": users["elec.wang"].id,
            "tester_id": users["qa.zhou"].id,
            "due_date": seed_demo.TODAY + timedelta(days=12),
            "labels": ["演示Case", "AI方案审查", "安全"],
            "project_name": "Aurora 三期导入",
        },
        "方案讨论",
        {
            "involves_software": True,
            "software_owner_id": users["sw.zhao"].id,
            "software_jira_key": "SWJIRA-2100",
            "update_scope": "EFEM 真空互锁回路与安全状态上报",
            "verify_method": "模拟失真空触发互锁测试 20 次",
            "verify_criteria": "互锁动作 100% 正确，无异常报警",
            "scheme_note": c2_note,
            "scheme_confirmed_note": c2_note,
            "scheme_locked": True,
            "electrical_scheme_ok": True,
            "electrical_scheme_by_id": users["elec.wang"].id,
            "process_scheme_ok": True,
            "process_scheme_by_id": users["proc.lin"].id,
            "software_scheme_ok": True,
            "software_scheme_by_id": users["sw.zhao"].id,
        },
    )
    add_comment(db, c2, users["sw.zhao"], "三方已按初版单路继电器方案完成会签锁定。如改为 EtherCAT + 双通道安全 PLC，请解锁更新方案。")
    watch(db, c2.id, admin.id)
    created.append((c2.key, "Case 2：三方已锁定方案（测 LLM 实质变更自动重签）", c2.title))

    # Case 3: In development, involves software, software_ready=False -> blocked from entering testing
    c3 = make_case(
        {
            "type": "requirement",
            "title": "[演示Case 3] Chiller 温控改走 EtherCAT 协议联调（软件就绪+测试门禁）",
            "description": (
                "【背景】将老款 Chiller RS-485 温控通讯切换为 EtherCAT 实时总线，提升温控采样周期。\n\n"
                "【演示路径】当前处于「开发完成」，电气侧已开发完毕，关联软件单 `SWJIRA-2048` 尚未就绪（`software_ready=否`）。\n"
                "1) 尝试直接推进到「测试中」→ 被「软件就绪门禁」拦截；\n"
                "2) 使用非测试账号（如 `elec.wang`）尝试进入测试 → 被测试角色门禁拦截；\n"
                "3) 勾选软件就绪（`sw.zhao` 或 `admin`）后，由测试人员 `qa.zhou`（或 `admin`）顺利转入「测试中」。"
            ),
            "priority": "high",
            "assignee_id": users["elec.wang"].id,
            "tester_id": users["qa.zhou"].id,
            "due_date": seed_demo.TODAY + timedelta(days=5),
            "labels": ["演示Case", "软硬联调", "测试门禁"],
            "project_name": "ALD 新机台联调",
        },
        "开发完成",
        {
            "involves_software": True,
            "software_owner_id": users["sw.zhao"].id,
            "software_ready": False,
            "software_note": "上位机 EtherCAT 从站 PDO 映射联调中，预计明日提测。",
            "software_jira_key": "SWJIRA-2048",
            "software_jira_snapshot": {
                "assignee": "赵工（软件）",
                "tester": "周工（测试）",
                "status": "开发中",
                "due_date": (seed_demo.TODAY + timedelta(days=4)).isoformat(),
                "fetched_at": seed_demo.NOW.isoformat(timespec="seconds"),
                "error": None,
            },
            "update_scope": "Chiller EtherCAT 通讯模块 + PLC 映射表 + 上位机驱动",
            "verify_method": "上机温控阶跃响应测试 + 连续 24 小时丢包率检测",
            "verify_criteria": "通讯周期 <= 10ms，24 小时零丢包，控温波动 <= ±0.2℃",
        },
    )
    add_comment(db, c3, users["elec.wang"], "PLC 侧 EtherCAT 组态与接线已完成，等待软件侧 SWJIRA-2048 就绪后一并转测。")
    add_comment(db, c3, users["sw.zhao"], "软件侧正在联调 PDO 周期同步，完成后会标记软件就绪并通知 @qa.zhou 。")
    watch(db, c3.id, admin.id)
    created.append((c3.key, "Case 3：软件就绪门禁 + 测试角色门禁", c3.title))

    # Case 4: Rough colloquial draft -> test AI Polish (grounded, no hallucination)
    c4 = make_case(
        {
            "type": "requirement",
            "title": "[演示Case 4] Load Port 光栅防误触发现场反馈（待AI润色）",
            "description": (
                "昨天晚班产线2号机loadport光栅又误报了大概三四次，操作员拿FOUP靠近的时候还没进危险区就停机，"
                "导致产能掉了差不多5%。现场看了一下可能是反射板角度有点偏加上灵敏度档位太高（现在是3档），"
                "希望能把防误触发滤波延时加到80ms，再把报警日志里加上具体的光栅通道号CH1~CH4，"
                "下周五出货前最好能验证完，找王工跟一下，周工测一下。"
            ),
            "priority": "medium",
            "assignee_id": users["elec.wang"].id,
            "tester_id": users["qa.zhou"].id,
            "due_date": seed_demo.TODAY + timedelta(days=6),
            "labels": ["演示Case", "AI润色", "客户反馈"],
            "project_name": "客户 C 定制改造",
        },
        "待评估",
        {},
    )
    watch(db, c4.id, admin.id)
    created.append((c4.key, "Case 4：口语化需求草稿（测 AI 润色防幻觉）", c4.title))

    # Case 5: Rework / failed test / overdue bug -> test SLA warning & reopen flow
    c5 = make_case(
        {
            "type": "bug",
            "title": "[演示Case 5] Orion-1 急停复位后冷却风扇未自启（测试打回+逾期预警）",
            "description": (
                "【复现步骤】\n"
                "1. Orion-1 机台正常运行中按下前端急停按钮；\n"
                "2. 旋开急停并按柜门黄色复位键；\n"
                "3. 观察电柜顶部 2# 散热风扇未恢复供电，约 12 分钟后触发电柜高温报警。\n\n"
                "【期望结果】安全继电器吸合后，散热风扇应在 3 秒内自动恢复运行。"
            ),
            "priority": "highest",
            "assignee_id": users["elec.wang"].id,
            "tester_id": users["qa.zhou"].id,
            "due_date": seed_demo.TODAY - timedelta(days=1),
            "labels": ["演示Case", "紧急", "安全"],
            "project_name": "电气安全合规 2026",
        },
        "测试未通过",
        {
            "update_scope": "安全继电器辅助触点 KM-2 控制回路",
            "verify_method": "连续 10 次急停-复位循环验证风扇启动与电流采样",
            "verify_criteria": "10/10 次在 3 秒内自启，温升正常",
            "test_passed": False,
            "remark": "第 3 次复位时 2# 风扇接触器未吸合，打回电气排查线圈自锁回路。",
        },
    )
    add_comment(db, c5, users["qa.zhou"], "@elec.wang @admin 实测第 3 次急停复位后风扇未启动，已打回「测试未通过」，请优先排查 KM-2 辅助触点。")
    watch(db, c5.id, admin.id)
    created.append((c5.key, "Case 5：测试打回 + 逾期 SLA 告警", c5.title))

    return created


def summarize_cascade_chains(db: Session, project_key: str) -> list[str]:
    project = db.scalar(select(Project).where(Project.key == project_key))
    if project is None:
        return []
    links = db.scalars(
        select(IssueLink)
        .join(Issue, Issue.id == IssueLink.source_id)
        .where(Issue.project_id == project.id, IssueLink.link_type == "blocks")
    ).all()
    if not links:
        return []
    by_id = {
        i.id: i
        for i in db.scalars(select(Issue).where(Issue.project_id == project.id))
    }
    return [
        (
            f"{by_id[link.source_id].key}({by_id[link.source_id].title[:16]}) -> "
            f"{by_id[link.target_id].key}({by_id[link.target_id].title[:16]})"
        )
        for link in links
        if link.source_id in by_id and link.target_id in by_id
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed rich local demo cases for Mira")
    parser.add_argument("--reset", action="store_true", help="delete and rebuild demo projects")
    parser.add_argument("--seed", type=int, default=20261128)
    args = parser.parse_args()

    ensure_local_dev_env()
    seed_demo.silence_outbound()

    def say(msg: str) -> None:
        print(msg, flush=True)

    rng = random.Random(args.seed)
    with session_factory()() as db:
        admin = db.scalar(select(User).where(User.username == get_settings().admin_user))
        if admin is None:
            sys.exit("Local admin user not found. Run `python -m backend.ops bootstrap` first.")

        seed_demo.apply_latest_templates(db, admin, say)
        seed_demo.recommend_templates(db, say)
        named_users = ensure_named_users(db)

        if args.reset:
            seed_demo.reset(db, say)

        assets = seed_demo.ensure_assets(db)
        people = seed_demo.People(db, rng)
        for dept in seed_demo.DEPARTMENTS:
            if db.scalar(select(Project.id).where(Project.key == dept.key)):
                say(f"{dept.key} already exists; use --reset to rebuild it")
                continue
            demo = seed_demo.Demo(db, dept, admin, people, assets, rng, say)
            demo.create_project()
            demo.plan()
            demo.build_events()
            demo.run()
            count = db.scalar(select(func.count(Issue.id)).where(Issue.project_id == demo.project.id))
            say(f"{dept.key} {dept.name}: {count} issues, lead {demo.lead.display_name}")

        elec = db.scalar(select(Project).where(Project.key == "ELEC"))
        assert elec is not None
        ensure_elec_demo_roles(db, elec, admin, named_users)

        ongoing = create_ongoing_project(db, admin, named_users, reset=args.reset)
        say(f"{ongoing.key} {ongoing.name}: ongoing mode ready")

        # Populate admin's My Work & notifications
        projects = {
            p.key: p
            for p in db.scalars(select(Project).where(Project.key.in_(("ELEC", "MECH", "PROD"))))
        }
        seed_my_work.reset(db)
        seed_my_work.join_projects(db, admin, projects)
        my_rng = random.Random(args.seed + 1)
        my_count = 0
        for idx, (pkey, itype, title, target, role, prio, due_in, age) in enumerate(seed_my_work.WORK, 1):
            project = projects.get(pkey)
            if project is None:
                continue
            peers = seed_my_work.colleagues(db, project, admin)
            if not peers:
                continue
            peer = my_rng.choice(peers)
            created_at = seed_demo.NOW - timedelta(days=age, hours=my_rng.randint(1, 7))
            payload: dict[str, Any] = {
                "type": itype,
                "title": title,
                "description": f"演示工作项：{title}。",
                "priority": prio,
                "due_date": seed_demo.TODAY + timedelta(days=due_in),
                "labels": ["演示"],
                "custom_fields": seed_my_work.required_fields(project, idx),
            }
            reporter = admin if role == "reporter" else peer
            if role == "assignee":
                payload["assignee_id"] = admin.id
                payload["tester_id"] = my_rng.choice(peers).id
            elif role == "tester":
                payload["assignee_id"] = peer.id
                payload["tester_id"] = admin.id
            else:
                payload["assignee_id"] = peer.id
                payload["tester_id"] = my_rng.choice(peers).id
            issue = create_issue(db, project, reporter, payload)
            issue.extra = {**(issue.extra or {}), "_demo": seed_my_work.MARK}
            statuses = {s.name: s for s in workflow.project_statuses(db, project.id)}
            if target in statuses:
                issue.status_id = statuses[target].id
            issue.created_at = created_at
            issue.updated_at = created_at + timedelta(hours=4)
            watch(db, issue.id, admin.id)
            if idx % 3 == 0:
                add_comment(
                    db,
                    issue,
                    peer,
                    my_rng.choice(seed_my_work.COMMENTS).format(me=admin.username),
                )
            db.commit()
            seed_demo.restamp_sla(issue, project)
            db.commit()
            my_count += 1
        say(f"my_work for {admin.username}: {my_count} issues")

        # Spotlight demo cases
        spotlight = create_showcase_cases(db, elec, admin, named_users)

        # Summary
        print("\n=== DEMO SEED SUMMARY ===")
        for p in db.scalars(select(Project).order_by(Project.key)):
            cnt = db.scalar(select(func.count(Issue.id)).where(Issue.project_id == p.id))
            bl = db.scalar(
                select(func.count(ProjectScheduleBaseline.id)).where(
                    ProjectScheduleBaseline.project_id == p.id
                )
            )
            mode = (p.settings or {}).get("work_mode", "delivery")
            print(f"PROJECT {p.key:5s} | mode={mode:8s} | issues={cnt:3d} | baselines={bl} | {p.name}")

        print("\n=== SPOTLIGHT CASES (ELEC) ===")
        for key, label, title in spotlight:
            print(f"  {key:8s} | {label} | {title}")

        print("\n=== ELEC CASCADE BLOCKING EDGES ===")
        for edge in summarize_cascade_chains(db, "ELEC"):
            print(f"  {edge}")

        print("\n=== DEMO ACCOUNTS (password: Demo123!) ===")
        for username, display_name, title, org_path, _ in NAMED_USERS:
            print(f"  {username:10s} | {display_name} | {title} | {org_path}")


if __name__ == "__main__":
    main()
