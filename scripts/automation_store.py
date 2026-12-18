#!/usr/bin/env python3
"""记忆辅助自动化任务引擎（纯文件、零依赖、仅由 Agent 创建，Web 端仅允许开关/试跑/删除）。

定位与边界：
- 严格作为记忆系统的辅助功能，异常完全隔离，绝不影响主记忆读写与宿主对话；
- 支持 4 种模式：
  1. `memory_hygiene`：后台定期检查/整理记忆、同步神经网图谱；
  2. `hook_reminder`：到期后在用户下次任意 Agent 对话 Hook 里自动提醒（如“明天早上提醒我 xxx”）；
  3. `scheduled_action`：定时触发器（如“下午 3 点提醒/执行某动作”）；
  4. `post_action`：后置动作自动化（如“提交代码后自动打包放到桌面”），支持失败回传 Agent 修复。
"""
from __future__ import annotations

import json
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from scripts import memory_engine, neural_portrait
except ImportError:
    import memory_engine  # type: ignore[no-redef]
    import neural_portrait  # type: ignore[no-redef]

AUTOMATIONS_FILENAME = "automations.json"
VALID_TASK_TYPES = ("memory_hygiene", "hook_reminder", "scheduled_action", "post_action")


def _now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(str(val).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_now().tzinfo)
        return dt
    except ValueError:
        return None


def automations_path(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / AUTOMATIONS_FILENAME


def _normalize_task(raw: Mapping[str, Any]) -> dict[str, Any]:
    now = _now_iso()
    ttype = str(raw.get("task_type") or "hook_reminder").strip().lower()
    if ttype not in VALID_TASK_TYPES:
        ttype = "hook_reminder"
    return {
        "id": str(raw.get("id") or f"auto_{uuid.uuid4().hex[:8]}"),
        "title": str(raw.get("title") or "未命名自动化任务").strip(),
        "task_type": ttype,
        "enabled": bool(raw.get("enabled", True)),
        "source_agent": str(raw.get("source_agent") or "agent").strip().lower(),
        "description": str(raw.get("description") or "").strip(),
        "trigger_at": str(raw.get("trigger_at") or "").strip() or None,
        "interval_minutes": int(raw.get("interval_minutes") or 0),
        "trigger_event": str(raw.get("trigger_event") or "").strip(),
        "reminder_text": str(raw.get("reminder_text") or "").strip(),
        "command": str(raw.get("command") or "").strip(),
        "cwd": str(raw.get("cwd") or "").strip(),
        "one_shot": bool(raw.get("one_shot", ttype == "hook_reminder")),
        "pending_delivery": bool(raw.get("pending_delivery", False)),
        "last_run_at": str(raw.get("last_run_at") or "").strip() or None,
        "last_status": str(raw.get("last_status") or "idle"),
        "last_output": str(raw.get("last_output") or "")[:400],
        "run_count": int(raw.get("run_count") or 0),
        "created_at": str(raw.get("created_at") or now),
        "updated_at": str(raw.get("updated_at") or now),
    }


def load_automations(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = memory_engine.ensure_store(base_dir)
    p = automations_path(root)
    if not p.is_file():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [_normalize_task(x) for x in raw if isinstance(x, dict)]
    except Exception:
        return []


def save_automations(tasks: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    root = memory_engine.ensure_store(base_dir)
    norm = [_normalize_task(x) for x in tasks]
    memory_engine._atomic_write_json(automations_path(root), norm)


def create_automation_by_agent(payload: Mapping[str, Any], *, source_agent: str, base_dir: Path | None = None) -> dict[str, Any]:
    """仅允许 Agent 创建或更新自动化任务（按标题去重）。"""
    agent = str(source_agent or payload.get("source_agent") or "").strip().lower()
    if not agent or agent == "web_ui":
        raise PermissionError("自动化任务仅允许由 Agent 根据对话创建，Web 页面仅支持开关与删除")
    root = memory_engine.ensure_store(base_dir)
    tasks = load_automations(root)
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("自动化任务缺少 title")

    now = _now_iso()
    data = dict(payload)
    data["source_agent"] = agent
    data["updated_at"] = now

    for i, t in enumerate(tasks):
        if t["title"].lower() == title.lower():
            merged = dict(t)
            merged.update({k: v for k, v in data.items() if v is not None})
            merged["id"] = t["id"]
            merged["created_at"] = t["created_at"]
            tasks[i] = _normalize_task(merged)
            save_automations(tasks, root)
            return tasks[i]

    task = _normalize_task(data)
    tasks.insert(0, task)
    save_automations(tasks, root)
    return task


def toggle_automation(task_id: str, enabled: bool, base_dir: Path | None = None) -> dict[str, Any]:
    root = memory_engine.ensure_store(base_dir)
    tasks = load_automations(root)
    for i, t in enumerate(tasks):
        if t["id"] == task_id:
            t["enabled"] = bool(enabled)
            t["updated_at"] = _now_iso()
            tasks[i] = t
            save_automations(tasks, root)
            return t
    raise KeyError(f"未找到自动化任务：{task_id}")


def delete_automation(task_id: str, base_dir: Path | None = None) -> bool:
    root = memory_engine.ensure_store(base_dir)
    tasks = load_automations(root)
    kept = [t for t in tasks if t["id"] != task_id]
    if len(kept) < len(tasks):
        save_automations(kept, root)
        return True
    return False


def _execute_single_task(task: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """安全隔离执行单个自动化任务，任何异常都只记录在本任务上，绝不抛出破坏主程序。"""
    now_iso = _now_iso()
    ttype = task["task_type"]
    try:
        if ttype == "memory_hygiene":
            audit_res = memory_engine.audit_and_repair(base_dir)
            purged = neural_portrait.purge_non_portrait_nodes(base_dir)
            task["last_status"] = "ok"
            task["last_output"] = f"巡检记忆 {audit_res['total_items']} 条（去重 {audit_res['deduped']}），净化人物拓扑非人际节点 {purged['removed_count']} 个"
        elif ttype == "hook_reminder":
            task["pending_delivery"] = True
            task["last_status"] = "pending_hook"
            task["last_output"] = f"已到达提醒时间，等待下次 Hook 弹出：{task.get('reminder_text') or task['title']}"
        elif ttype in {"scheduled_action", "post_action"}:
            cmd = str(task.get("command") or "").strip()
            if cmd:
                cwd = str(task.get("cwd") or "").strip() or None
                proc = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                if proc.returncode == 0:
                    task["last_status"] = "ok"
                    task["last_output"] = (proc.stdout or "执行成功").strip()[-300:]
                else:
                    task["last_status"] = "failed"
                    task["pending_delivery"] = True
                    task["last_output"] = f"执行失败(rc={proc.returncode})：{(proc.stderr or proc.stdout).strip()[-280:]}"
            else:
                task["pending_delivery"] = True
                task["last_status"] = "pending_hook"
                task["last_output"] = f"定时任务到点，交由 Agent 处理：{task.get('reminder_text') or task['description'] or task['title']}"
        task["last_run_at"] = now_iso
        task["run_count"] = int(task.get("run_count") or 0) + 1
        task["updated_at"] = now_iso
        if task.get("one_shot") and task["last_status"] == "ok":
            task["enabled"] = False
    except Exception as exc:
        task["last_status"] = "failed"
        task["pending_delivery"] = True
        task["last_output"] = f"异常（已隔离不影响主程序）：{exc}"
        task["last_run_at"] = now_iso
        task["updated_at"] = now_iso
    return task


def run_task_now(task_id: str, base_dir: Path | None = None) -> dict[str, Any]:
    root = memory_engine.ensure_store(base_dir)
    tasks = load_automations(root)
    for i, t in enumerate(tasks):
        if t["id"] == task_id:
            tasks[i] = _execute_single_task(t, base_dir=root)
            save_automations(tasks, root)
            return tasks[i]
    raise KeyError(f"未找到自动化任务：{task_id}")


def run_due_automations(base_dir: Path | None = None, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """由后台守护顺手检查并执行到期任务（绝不抛出异常）。"""
    root = memory_engine.ensure_store(base_dir)
    tasks = load_automations(root)
    if not tasks:
        return []
    cur = now or _now()
    ran: list[dict[str, Any]] = []
    dirty = False

    for i, t in enumerate(tasks):
        if not t.get("enabled", True):
            continue
        if t["task_type"] == "post_action":
            continue
        due = False
        trig_dt = _parse_iso(t.get("trigger_at"))
        last_dt = _parse_iso(t.get("last_run_at"))
        iv_min = int(t.get("interval_minutes") or 0)

        if trig_dt is not None and cur >= trig_dt:
            if last_dt is None or (iv_min > 0 and cur >= last_dt + timedelta(minutes=iv_min)):
                due = True
        elif iv_min > 0:
            if last_dt is None or cur >= last_dt + timedelta(minutes=iv_min):
                due = True

        if due:
            tasks[i] = _execute_single_task(t, base_dir=root)
            ran.append(tasks[i])
            dirty = True

    if dirty:
        save_automations(tasks, root)
    return ran


def pop_due_hook_reminders(base_dir: Path | None = None, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """Hook 调用时检查所有到期提醒 / 失败待修复的自动化任务并弹出给 Agent。"""
    root = memory_engine.ensure_store(base_dir)
    tasks = load_automations(root)
    if not tasks:
        return []
    cur = now or _now()
    deliveries: list[dict[str, Any]] = []
    dirty = False

    for i, t in enumerate(tasks):
        if not t.get("enabled", True) and not t.get("pending_delivery"):
            continue
        trig_dt = _parse_iso(t.get("trigger_at"))
        is_due_reminder = t["task_type"] == "hook_reminder" and trig_dt is not None and cur >= trig_dt and not t.get("last_run_at")
        if t.get("pending_delivery") or is_due_reminder:
            deliveries.append(dict(t))
            t["pending_delivery"] = False
            t["last_run_at"] = _now_iso()
            t["run_count"] = int(t.get("run_count") or 0) + 1
            if t.get("last_status") != "failed":
                t["last_status"] = "delivered"
            if t.get("one_shot"):
                t["enabled"] = False
            tasks[i] = t
            dirty = True

    if dirty:
        save_automations(tasks, root)
    return deliveries
