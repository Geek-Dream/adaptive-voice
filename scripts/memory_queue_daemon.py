#!/usr/bin/env python3
"""轻量常驻异步记忆队列守护（非 MCP、无端口、纯文件队列 + 3 次重试 + 死信全局告警）。

职责：
1. `enqueue_write()`：任何 Agent / Hook `<5ms` 原子落盘到 `queue/inbox/`，绝不阻塞对话，绝不多 Agent 抢锁。
2. 极端降级兜底：主目录不可写时，立刻落盘到 `~/.local-assistant/emergency_inbox/` 保底，待守护恢复自动回收。
3. 常驻单实例后台守护进程顺序消费 `inbox/`、`emergency/`、`retry/`，执行规范校验、隐私门禁、去重强化与落盘。
4. 失败自动重试最多 3 次；超过 3 次移入 `failed/` 并写入 `write_alerts.json`，此后任何接入记忆的 Agent 都会收到告警通知。
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from scripts import automation_store, code_audit_store, memory_engine, neural_portrait, symbol_protocol
except ImportError:
    import automation_store  # type: ignore[no-redef]
    import code_audit_store  # type: ignore[no-redef]
    import memory_engine  # type: ignore[no-redef]
    import neural_portrait  # type: ignore[no-redef]
    import symbol_protocol  # type: ignore[no-redef]

MAX_RETRIES = 3
EMERGENCY_FALLBACK_DIR = Path.home() / ".local-assistant" / "emergency_inbox"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def queue_root(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / "queue"


def pid_file_path(base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve() / "queue" / "daemon.pid"
    return Path.home() / ".local-assistant" / "memory_queue_daemon.pid"


def alerts_path(base_dir: Path | None = None) -> Path:
    return queue_root(base_dir) / "write_alerts.json"


def events_path(base_dir: Path | None = None) -> Path:
    return queue_root(base_dir) / "write_events.jsonl"


def ensure_queue_dirs(base_dir: Path | None = None) -> dict[str, Path]:
    qroot = queue_root(base_dir)
    dirs = {
        "root": qroot,
        "inbox": qroot / "inbox",
        "processing": qroot / "processing",
        "retry": qroot / "retry",
        "failed": qroot / "failed",
        "emergency": qroot / "emergency",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def _append_event(event: Mapping[str, Any], base_dir: Path | None = None) -> None:
    try:
        ep = events_path(base_dir)
        ep.parent.mkdir(parents=True, exist_ok=True)
        with ep.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(event), ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_write_events(limit: int = 40, base_dir: Path | None = None) -> list[dict[str, Any]]:
    ep = events_path(base_dir)
    if not ep.is_file():
        return []
    out: list[dict[str, Any]] = []
    try:
        lines = ep.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
        for ln in lines:
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return list(reversed(out))


def load_alerts(base_dir: Path | None = None) -> list[dict[str, Any]]:
    ap = alerts_path(base_dir)
    if not ap.is_file():
        return []
    try:
        raw = json.loads(ap.read_text(encoding="utf-8"))
        return [a for a in raw if isinstance(a, dict)] if isinstance(raw, list) else []
    except Exception:
        return []


def save_alerts(alerts: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    ap = alerts_path(base_dir)
    memory_engine._atomic_write_json(ap, alerts[-50:])


def get_active_alerts(base_dir: Path | None = None) -> list[dict[str, Any]]:
    return [a for a in load_alerts(base_dir) if not a.get("acknowledged")]


def acknowledge_alerts(alert_ids: list[str] | None = None, base_dir: Path | None = None) -> int:
    alerts = load_alerts(base_dir)
    now = _now_iso()
    count = 0
    id_set = {str(x) for x in alert_ids} if alert_ids else None
    for a in alerts:
        if not a.get("acknowledged") and (id_set is None or a.get("id") in id_set):
            a["acknowledged"] = True
            a["acknowledged_at"] = now
            count += 1
    if count:
        save_alerts(alerts, base_dir)
    return count


def _record_dead_letter_alert(task: Mapping[str, Any], error: str, dead_path: Path, base_dir: Path | None = None) -> None:
    alerts = load_alerts(base_dir)
    cfg = memory_engine.load_config(base_dir)
    sym = symbol_protocol.resolve_symbol("anomaly", cfg.get("symbol_protocol"))
    alert = {
        "id": f"alt_{uuid.uuid4().hex[:8]}",
        "task_id": task.get("task_id"),
        "kind": task.get("kind"),
        "source_agent": task.get("source_agent", "unknown"),
        "title": str((task.get("payload") or {}).get("title") or (task.get("payload") or {}).get("label") or (task.get("payload") or {}).get("summary") or task.get("kind"))[:80],
        "attempts": int(task.get("attempts") or MAX_RETRIES),
        "error": str(error)[:240],
        "dead_letter_path": str(dead_path),
        "symbol": sym,
        "created_at": _now_iso(),
        "acknowledged": False,
    }
    alerts.insert(0, alert)
    save_alerts(alerts, base_dir)
    memory_engine.append_guardian_log(
        f"{sym} [写入失败告警] task={task.get('task_id')} kind={task.get('kind')} 重试超过 {MAX_RETRIES} 次：{error}",
        base_dir,
    )


def enqueue_write(
    kind: str,
    payload: Mapping[str, Any],
    *,
    source_agent: str = "manual",
    event_hint: str = "passive_add",
    base_dir: Path | None = None,
    emergency_dir: Path | None = None,
) -> dict[str, Any]:
    """`<5ms` 非阻塞异步入队：原子写入单个 JSON 文件，主目录异常时自动落应急目录保底。"""
    task_id = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}"
    task = {
        "task_id": task_id,
        "kind": str(kind or "memory_upsert").strip(),
        "source_agent": str(source_agent or "manual").strip().lower(),
        "event_hint": str(event_hint or "passive_add").strip(),
        "payload": dict(payload or {}),
        "attempts": 0,
        "max_retries": MAX_RETRIES,
        "created_at": _now_iso(),
        "last_error": "",
    }

    # 检查只读模式：若已停用写入，直接拒绝并明确告知（除非显式维护指令）
    try:
        cfg = memory_engine.load_config(base_dir)
        if not cfg.get("write_enabled", True) and not payload.get("_force_write"):
            return {
                "ok": False,
                "blocked": True,
                "reason": "write_disabled",
                "message": "当前记忆系统已关闭写入（只读模式），本次未入队",
            }
    except Exception:
        pass

    filename = f"{task_id}.json"
    try:
        dirs = ensure_queue_dirs(base_dir)
        target = dirs["inbox"] / filename
        memory_engine._atomic_write_json(target, task)
        return {
            "ok": True,
            "task_id": task_id,
            "path": str(target),
            "emergency": False,
        }
    except Exception as exc:
        # 极端降级：主目录异常时立刻建本地应急目录抢救落盘，绝不卡死 Agent
        fb_dir = Path(emergency_dir) if emergency_dir is not None else EMERGENCY_FALLBACK_DIR
        try:
            fb_dir.mkdir(parents=True, exist_ok=True)
            task["emergency_reason"] = str(exc)
            fb_target = fb_dir / filename
            fb_target.write_text(json.dumps(task, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return {
                "ok": True,
                "task_id": task_id,
                "path": str(fb_target),
                "emergency": True,
                "warning": f"主目录写入异常，已转存本地应急目录：{fb_target}",
            }
        except Exception as exc2:
            return {
                "ok": False,
                "task_id": task_id,
                "emergency": True,
                "error": f"主目录与应急目录均写入失败：{exc} / {exc2}",
            }


def _validate_and_dispatch(task: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """守护进程内部：严格规范校验 + 路由分发落盘。"""
    kind = str(task.get("kind") or "").strip()
    source_agent = str(task.get("source_agent") or "manual").strip().lower()
    payload = dict(task.get("payload") or {})
    payload.setdefault("source_agent", source_agent)

    cfg = memory_engine.load_config(base_dir)
    if not cfg.get("write_enabled", True) and not payload.get("_force_write"):
        raise PermissionError("记忆写入已被管理员停用（只读模式）")

    if kind == "memory_upsert":
        if not str(payload.get("title") or "").strip() and not str(payload.get("content") or "").strip():
            raise ValueError("memory_upsert 缺少 title 和 content")
        payload.setdefault("write_origin", task.get("event_hint") or "explicit_write")
        res = memory_engine.upsert_item(payload, base_dir=base_dir)
        return {
            "event_type": res.get("_event_type", "explicit_write"),
            "is_sensitive": bool(res.get("_is_sensitive")),
            "summary": f"记忆「{res.get('title', '')}」({res.get('id', '')})",
            "result_id": res.get("id"),
        }

    if kind == "topology_chain":
        nodes_spec = payload.get("nodes") if isinstance(payload.get("nodes"), list) else []
        cross_links = payload.get("cross_links") if isinstance(payload.get("cross_links"), list) else []
        res = neural_portrait.upsert_topology_chain(nodes_spec, cross_links=cross_links, base_dir=base_dir)
        return {
            "event_type": "update",
            "is_sensitive": False,
            "summary": f"人物拓扑关系链（{len(res.get('nodes') or [])} 节点，{len(res.get('cross_edges') or [])} 横向互连）",
            "result_id": f"chain_{len(res.get('nodes') or [])}",
        }

    if kind == "automation_upsert":
        atask = automation_store.create_automation_by_agent(payload, source_agent=source_agent, base_dir=base_dir)
        return {
            "event_type": "explicit_write",
            "is_sensitive": False,
            "summary": f"自动化任务「{atask['title']}」({atask['task_type']})",
            "result_id": atask["id"],
        }

    if kind == "memory_cross_verify":
        res = memory_engine.cross_verify_memory(
            acting_agent=source_agent,
            verified_item_id=payload.get("verified_item_id"),
            wrong_item_ids=payload.get("wrong_item_ids") or [],
            correct_title=str(payload.get("correct_title") or ""),
            correct_content=str(payload.get("correct_content") or ""),
            note=str(payload.get("note") or ""),
            category=str(payload.get("category") or "general"),
            tags=payload.get("tags"),
            base_dir=base_dir,
        )
        return {
            "event_type": res.get("event_type", "reinforce"),
            "is_sensitive": memory_engine.detect_sensitive(str(payload.get("correct_content") or "")),
            "summary": f"跨 Agent 交叉验证 -> {res.get('own_verified_id')}（备注他人 {len(res.get('annotated_peer_ids') or [])} 条）",
            "result_id": res.get("own_verified_id"),
        }

    if kind == "portrait_signal":
        res = neural_portrait.ingest_portrait_signal(payload, base_dir=base_dir)
        if res.get("skipped"):
            return {
                "event_type": "passive_add",
                "is_sensitive": False,
                "summary": f"肖像已关闭，跳过线索「{payload.get('label', '')}」",
                "skipped": True,
            }
        node = res.get("node") or {}
        return {
            "event_type": res.get("event_type", "passive_add"),
            "is_sensitive": node.get("level") == "L2",
            "summary": f"肖像节点「{node.get('label', '')}」({node.get('kind', '')})",
            "result_id": node.get("id"),
        }

    if kind == "music_play":
        tr = neural_portrait.record_music_play(
            str(payload.get("title") or ""),
            artist=str(payload.get("artist") or ""),
            player=str(payload.get("player") or ""),
            mood_tags=payload.get("mood_tags"),
            increment=int(payload.get("increment") or 1),
            base_dir=base_dir,
        )
        return {
            "event_type": "reinforce" if tr.get("play_count", 1) > 1 else "passive_add",
            "is_sensitive": False,
            "summary": f"听歌偏好：《{tr['title']}》(累计 {tr['play_count']} 次)",
            "result_id": tr["id"],
        }

    if kind == "graph_link":
        edge = neural_portrait.link_graph_nodes(
            str(payload.get("source_id") or ""),
            str(payload.get("target_id") or ""),
            str(payload.get("relation") or "关联"),
            weight=float(payload.get("weight") or 2.0),
            base_dir=base_dir,
        )
        return {
            "event_type": "update",
            "is_sensitive": False,
            "summary": f"图谱关联 {edge['source']} -[{edge['relation']}]-> {edge['target']}",
            "result_id": edge["id"],
        }

    if kind == "code_lesson":
        res = code_audit_store.upsert_code_lesson(payload, base_dir=base_dir)
        return {
            "event_type": res.get("_event_type", "passive_add"),
            "is_sensitive": False,
            "summary": f"代码错题「{res.get('title', '')}」(verified={res.get('verified')})",
            "result_id": res.get("id"),
        }

    if kind == "audit_record":
        res = code_audit_store.append_audit_record(payload, base_dir=base_dir)
        return {
            "event_type": "explicit_write",
            "is_sensitive": False,
            "summary": f"变更留痕[{res.get('requester', '')}] {res.get('summary', '')[:60]}",
            "result_id": res.get("id"),
        }

    if kind == "batch_items":
        raw_items = payload.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError("batch_items 缺少有效 items 列表")
        ok_cnt = 0
        for row in raw_items:
            if isinstance(row, Mapping):
                row_copy = dict(row)
                row_copy.setdefault("source_agent", source_agent)
                row_copy.setdefault("write_origin", "batch")
                memory_engine.upsert_item(row_copy, base_dir=base_dir)
                ok_cnt += 1
        return {
            "event_type": "batch",
            "is_sensitive": False,
            "summary": f"批量写入 {ok_cnt} 条记忆",
            "result_id": f"batch_{ok_cnt}",
        }

    raise ValueError(f"不支持的队列任务类型：{kind}")


def _harvest_emergency(dirs: dict[str, Path], emergency_dir: Path | None = None) -> int:
    """将应急兜底目录里积压的任务安全回收进正式 inbox。"""
    moved = 0
    for src_dir in (dirs["emergency"], emergency_dir or EMERGENCY_FALLBACK_DIR):
        if not src_dir.is_dir():
            continue
        for fp in sorted(src_dir.glob("*.json")):
            dst = dirs["inbox"] / fp.name
            try:
                shutil.move(str(fp), str(dst))
                moved += 1
            except OSError:
                continue
    return moved


def process_queue_once(
    base_dir: Path | None = None,
    *,
    max_batch: int = 50,
    emergency_dir: Path | None = None,
) -> dict[str, Any]:
    """顺序消费一轮队列（inbox + emergency + retry），单条失败重试最多 3 次，超过进 dead-letter + 告警。"""
    dirs = ensure_queue_dirs(base_dir)
    recovered = _harvest_emergency(dirs, emergency_dir=emergency_dir)
    cfg = memory_engine.load_config(base_dir)
    sym_cfg = cfg.get("symbol_protocol")

    candidates = sorted(dirs["inbox"].glob("*.json")) + sorted(dirs["retry"].glob("*.json"))
    processed = 0
    succeeded = 0
    retried = 0
    dead_lettered = 0

    for fp in candidates[:max_batch]:
        proc_path = dirs["processing"] / fp.name
        try:
            os.replace(fp, proc_path)
        except OSError:
            continue

        processed += 1
        try:
            task = json.loads(proc_path.read_text(encoding="utf-8"))
            if not isinstance(task, dict):
                raise ValueError("队列文件不是合法 JSON 对象")
        except Exception as exc:
            dead_path = dirs["failed"] / fp.name
            try:
                os.replace(proc_path, dead_path)
            except OSError:
                pass
            _record_dead_letter_alert({"task_id": fp.stem, "kind": "corrupted", "attempts": MAX_RETRIES}, str(exc), dead_path, base_dir)
            dead_lettered += 1
            continue

        try:
            outcome = _validate_and_dispatch(task, base_dir=base_dir)
            proc_path.unlink(missing_ok=True)
            succeeded += 1
            ev_type = str(outcome.get("event_type") or "passive_add")
            is_sens = bool(outcome.get("is_sensitive"))
            badge = symbol_protocol.format_badge(ev_type, outcome.get("summary", ""), sym_cfg, is_sensitive=is_sens)
            _append_event(
                {
                    "at": _now_iso(),
                    "task_id": task.get("task_id"),
                    "kind": task.get("kind"),
                    "source_agent": task.get("source_agent", "manual"),
                    "event_type": ev_type,
                    "is_sensitive": is_sens,
                    "symbol": symbol_protocol.resolve_symbol(ev_type, sym_cfg),
                    "badge": badge,
                    "status": "ok" if not outcome.get("skipped") else "skipped",
                    "result_id": outcome.get("result_id"),
                },
                base_dir=base_dir,
            )
        except Exception as exc:
            attempts = int(task.get("attempts") or 0) + 1
            task["attempts"] = attempts
            task["last_error"] = str(exc)
            task["last_attempt_at"] = _now_iso()
            max_r = max(1, int(task.get("max_retries") or MAX_RETRIES))
            if attempts >= max_r:
                dead_path = dirs["failed"] / fp.name
                memory_engine._atomic_write_json(dead_path, task)
                proc_path.unlink(missing_ok=True)
                _record_dead_letter_alert(task, str(exc), dead_path, base_dir)
                _append_event(
                    {
                        "at": _now_iso(),
                        "task_id": task.get("task_id"),
                        "kind": task.get("kind"),
                        "source_agent": task.get("source_agent", "manual"),
                        "event_type": "anomaly",
                        "symbol": symbol_protocol.resolve_symbol("anomaly", sym_cfg),
                        "badge": symbol_protocol.format_badge("anomaly", f"写入失败({attempts}/{max_r}): {exc}", sym_cfg),
                        "status": "dead_letter",
                    },
                    base_dir=base_dir,
                )
                dead_lettered += 1
            else:
                retry_path = dirs["retry"] / fp.name
                memory_engine._atomic_write_json(retry_path, task)
                proc_path.unlink(missing_ok=True)
                retried += 1

    return {
        "recovered_emergency": recovered,
        "processed": processed,
        "succeeded": succeeded,
        "retried": retried,
        "dead_lettered": dead_lettered,
    }


def requeue_dead_letters(task_ids: list[str] | None = None, base_dir: Path | None = None) -> int:
    """将死信队列中的任务重新放回 inbox 重试。"""
    dirs = ensure_queue_dirs(base_dir)
    moved = 0
    id_set = {str(x) for x in task_ids} if task_ids else None
    for fp in sorted(dirs["failed"].glob("*.json")):
        try:
            task = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        tid = str(task.get("task_id") or fp.stem)
        if id_set is not None and tid not in id_set:
            continue
        task["attempts"] = 0
        task["last_error"] = ""
        memory_engine._atomic_write_json(dirs["inbox"] / fp.name, task)
        fp.unlink(missing_ok=True)
        moved += 1
    if moved:
        acknowledge_alerts(base_dir=base_dir)
    return moved


def list_dead_letters(base_dir: Path | None = None) -> list[dict[str, Any]]:
    dirs = ensure_queue_dirs(base_dir)
    out: list[dict[str, Any]] = []
    for fp in sorted(dirs["failed"].glob("*.json"), reverse=True)[:50]:
        try:
            obj = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                obj["_file"] = str(fp)
                out.append(obj)
        except Exception:
            out.append({"task_id": fp.stem, "kind": "corrupted", "_file": str(fp)})
    return out


def inspect_queues(base_dir: Path | None = None) -> dict[str, list[dict[str, Any]]]:
    """检视所有队列分区的完整明细（inbox / retry / failed / emergency）。"""
    dirs = ensure_queue_dirs(base_dir)
    res: dict[str, list[dict[str, Any]]] = {}
    for bucket in ("inbox", "retry", "failed", "emergency"):
        rows: list[dict[str, Any]] = []
        for fp in sorted(dirs[bucket].glob("*.json"), reverse=True)[:60]:
            try:
                obj = json.loads(fp.read_text(encoding="utf-8"))
                if not isinstance(obj, dict):
                    obj = {"task_id": fp.stem, "kind": "corrupted"}
            except Exception as exc:
                obj = {"task_id": fp.stem, "kind": "corrupted", "last_error": str(exc)}
            payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
            rows.append(
                {
                    "bucket": bucket,
                    "task_id": str(obj.get("task_id") or fp.stem),
                    "kind": str(obj.get("kind") or "unknown"),
                    "source_agent": str(obj.get("source_agent") or "unknown"),
                    "title": str(payload.get("title") or payload.get("label") or payload.get("summary") or obj.get("kind") or fp.stem)[:100],
                    "content_preview": str(payload.get("content") or payload.get("summary") or json.dumps(payload, ensure_ascii=False))[:320],
                    "attempts": int(obj.get("attempts") or 0),
                    "max_retries": int(obj.get("max_retries") or MAX_RETRIES),
                    "last_error": str(obj.get("last_error") or ""),
                    "created_at": str(obj.get("created_at") or ""),
                    "last_attempt_at": str(obj.get("last_attempt_at") or ""),
                    "file": str(fp),
                }
            )
        res[bucket] = rows
    return res


def _find_task_file(task_id: str, base_dir: Path | None = None) -> tuple[str, Path] | None:
    dirs = ensure_queue_dirs(base_dir)
    for bucket in ("failed", "retry", "inbox", "emergency"):
        for fp in dirs[bucket].glob("*.json"):
            if fp.stem == task_id:
                return bucket, fp
            try:
                obj = json.loads(fp.read_text(encoding="utf-8"))
                if isinstance(obj, dict) and str(obj.get("task_id") or "") == task_id:
                    return bucket, fp
            except Exception:
                continue
    return None


def requeue_task(task_id: str, *, allow_sensitive: bool = False, base_dir: Path | None = None) -> dict[str, Any]:
    """单条任务重新入队（可选标记允许敏感写入），并清除对应失败告警。"""
    found = _find_task_file(task_id, base_dir)
    if found is None:
        raise KeyError(f"队列中未找到任务：{task_id}")
    _bucket, fp = found
    dirs = ensure_queue_dirs(base_dir)
    task = json.loads(fp.read_text(encoding="utf-8"))
    task["attempts"] = 0
    task["last_error"] = ""
    if allow_sensitive and isinstance(task.get("payload"), dict):
        task["payload"]["allow_sensitive"] = True
    dst = dirs["inbox"] / fp.name
    memory_engine._atomic_write_json(dst, task)
    if fp != dst:
        fp.unlink(missing_ok=True)
    # 清除该 task 的活跃告警
    alerts = load_alerts(base_dir)
    changed = False
    for a in alerts:
        if a.get("task_id") == task_id and not a.get("acknowledged"):
            a["acknowledged"] = True
            a["acknowledged_at"] = _now_iso()
            changed = True
    if changed:
        save_alerts(alerts, base_dir)
    return {"ok": True, "task_id": task_id, "requeued_to": str(dst)}


def force_consume_task(task_id: str, *, allow_sensitive: bool = False, base_dir: Path | None = None) -> dict[str, Any]:
    """用户或 Agent 主动立刻消费并写入指定队列任务（绕过等待，立即返回结果）。"""
    found = _find_task_file(task_id, base_dir)
    if found is None:
        raise KeyError(f"队列中未找到任务：{task_id}")
    _bucket, fp = found
    task = json.loads(fp.read_text(encoding="utf-8"))
    if allow_sensitive and isinstance(task.get("payload"), dict):
        task["payload"]["allow_sensitive"] = True
    outcome = _validate_and_dispatch(task, base_dir=base_dir)
    fp.unlink(missing_ok=True)
    # 清除该 task 的活跃告警
    alerts = load_alerts(base_dir)
    changed = False
    for a in alerts:
        if a.get("task_id") == task_id and not a.get("acknowledged"):
            a["acknowledged"] = True
            a["acknowledged_at"] = _now_iso()
            changed = True
    if changed:
        save_alerts(alerts, base_dir)
    cfg = memory_engine.load_config(base_dir)
    sym_cfg = cfg.get("symbol_protocol")
    ev_type = str(outcome.get("event_type") or "explicit_write")
    _append_event(
        {
            "at": _now_iso(),
            "task_id": task_id,
            "kind": task.get("kind"),
            "source_agent": task.get("source_agent", "manual"),
            "event_type": ev_type,
            "symbol": symbol_protocol.resolve_symbol(ev_type, sym_cfg),
            "badge": symbol_protocol.format_badge(ev_type, f"[主动消费] {outcome.get('summary', '')}", sym_cfg),
            "status": "ok",
            "result_id": outcome.get("result_id"),
        },
        base_dir=base_dir,
    )
    return {"ok": True, "task_id": task_id, "outcome": outcome}


def delete_queue_task(task_id: str, base_dir: Path | None = None) -> bool:
    found = _find_task_file(task_id, base_dir)
    if found is None:
        return False
    _bucket, fp = found
    fp.unlink(missing_ok=True)
    alerts = load_alerts(base_dir)
    changed = False
    for a in alerts:
        if a.get("task_id") == task_id and not a.get("acknowledged"):
            a["acknowledged"] = True
            a["acknowledged_at"] = _now_iso()
            changed = True
    if changed:
        save_alerts(alerts, base_dir)
    return True


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 5
        try:
            return kernel.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def daemon_status(base_dir: Path | None = None) -> dict[str, Any]:
    dirs = ensure_queue_dirs(base_dir)
    pf = pid_file_path(base_dir)
    pid = 0
    running = False
    if pf.is_file():
        try:
            pid = int(pf.read_text(encoding="utf-8").strip())
            running = _pid_alive(pid)
        except (OSError, ValueError):
            pid = 0
            running = False

    mem_mb = None
    if running and pid:
        try:
            out = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True, timeout=2).strip()
            if out.isdigit():
                mem_mb = round(int(out) / 1024.0, 1)
        except Exception:
            pass

    cfg = memory_engine.load_config(base_dir)
    return {
        "running": running,
        "pid": pid if running else None,
        "memory_mb": mem_mb,
        "pid_file": str(pf),
        "interval_sec": max(0.5, float(cfg.get("daemon_interval_sec") or 1)),
        "queue_counts": {
            "inbox": len(list(dirs["inbox"].glob("*.json"))),
            "retry": len(list(dirs["retry"].glob("*.json"))),
            "failed": len(list(dirs["failed"].glob("*.json"))),
            "emergency": len(list(dirs["emergency"].glob("*.json"))),
        },
        "active_alerts": get_active_alerts(base_dir),
        "recent_events": read_write_events(limit=25, base_dir=base_dir),
        "logs": memory_engine.read_guardian_logs(limit=25, base_dir=base_dir),
    }


def start_daemon(base_dir: Path | None = None) -> dict[str, Any]:
    st = daemon_status(base_dir)
    if st["running"]:
        return {**st, "message": "异步记忆队列守护已在运行"}
    pf = pid_file_path(base_dir)
    pf.parent.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).resolve()
    py = sys.executable or "python3"
    cmd = [py, str(script), "--loop"]
    if base_dir is not None:
        cmd.extend(["--base-dir", str(Path(base_dir).expanduser().resolve())])
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=os.name != "nt",
        creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0,
    )
    pf.write_text(str(proc.pid), encoding="utf-8")
    memory_engine.append_guardian_log(f"[队列守护启动] PID={proc.pid}", base_dir)
    time.sleep(0.15)
    return {**daemon_status(base_dir), "message": "异步记忆队列守护已启动"}


def stop_daemon(base_dir: Path | None = None) -> dict[str, Any]:
    st = daemon_status(base_dir)
    pf = pid_file_path(base_dir)
    if st["running"] and st["pid"]:
        try:
            os.kill(int(st["pid"]), signal.SIGTERM)
        except OSError:
            pass
        memory_engine.append_guardian_log(f"[队列守护停止] PID={st['pid']}", base_dir)
    try:
        pf.unlink(missing_ok=True)
    except OSError:
        pass
    time.sleep(0.1)
    return {**daemon_status(base_dir), "message": "异步记忆队列守护已停止"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Adaptive Memory Async Queue Daemon")
    parser.add_argument("--loop", action="store_true", help="常驻后台顺序消费异步写入队列")
    parser.add_argument("--once", action="store_true", help="单次处理队列并退出")
    parser.add_argument("--base-dir", default="", help="自定义记忆目录")
    args = parser.parse_args(argv)
    bdir = Path(args.base_dir).expanduser().resolve() if args.base_dir else None

    if args.once or not args.loop:
        res = process_queue_once(bdir)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    pf = pid_file_path(bdir)
    pf.parent.mkdir(parents=True, exist_ok=True)
    pf.write_text(str(os.getpid()), encoding="utf-8")
    running = True

    def _stop(_sig, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    last_audit = 0.0
    last_auto = 0.0
    while running:
        try:
            process_queue_once(bdir)
            cfg = memory_engine.load_config(bdir)
            now_t = time.monotonic()
            if now_t - last_auto >= 15.0:
                try:
                    automation_store.run_due_automations(bdir)
                except Exception:
                    pass
                last_auto = now_t
            audit_iv = max(60, int(cfg.get("audit_interval_sec") or 300))
            if now_t - last_audit >= audit_iv:
                memory_engine.audit_and_repair(bdir)
                last_audit = now_t
        except Exception as exc:
            memory_engine.append_guardian_log(f"[队列守护异常] {exc}", bdir)
        gc.collect()
        time.sleep(1.0)

    try:
        pf.unlink(missing_ok=True)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
