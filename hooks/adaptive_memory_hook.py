#!/usr/bin/env python3
"""Adaptive Memory & Portrait 独立多宿主 Hook（零 MCP、纯文件、`<50ms` 极简召回 + `<5ms` 异步入队）。

支持事件：
- SessionStart：拉起异步队列守护（如未运行）+ 注入死信写入告警 + 按 Agent ACL 注入肖像基础上下文与写回协议。
- UserPromptSubmit / PreInvocation：毫秒级按需压缩召回（多 Agent 记忆 + 已验证错题本 + 回溯防背锅账本 + 图谱扩散激活），并缓存本轮上下文供 Stop 使用。
- Stop：任务彻底完成后异步把结构化记忆、显式记忆指令、肖像线索与防背锅留痕写入队列 `inbox/`，`<5ms` 返回绝不阻塞用户下一句输入。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
for p in (str(SKILL_ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts import (  # noqa: E402
    automation_store,
    behavior_collector,
    code_audit_store,
    memory_engine,
    memory_queue_daemon,
    neural_portrait,
    symbol_protocol,
)

HOOK_MARKER = "hooks/adaptive_memory_hook.py"

COMMIT_BLOCK_RE = re.compile(r"<!--\s*ADAPTIVE_MEMORY_COMMIT\s*(\{.*?\})\s*-->", re.DOTALL)
EXPLICIT_REMEMBER_RE = re.compile(
    r"(?:请?帮我记住|记住一下|记住[:：]?|别忘了[:：]?|以后都(?:要|按|用)|记录一下[:：]?|写进记忆[:：]?)\s*(.+)"
)
PASSIVE_CONCLUSION_RE = re.compile(
    r"(?:根因[:：]|结论[:：]|已修复[:：]|最终方案[:：]|会议纪要[:：]|排查结果[:：])\s*([^\n]{12,180})"
)
AUDIT_SAVE_HINT_RE = re.compile(
    r"(?:(?:运维|产品|领导|客户|对方|刚刚|又说)(?:让|要求|通知|说)?).{0,50}(?:改|修|调整|更新|执行|SQL|脚本|配置)|"
    r"(?:之前还好好的.{0,30}(?:报错|挂了|不行|异常))",
    re.IGNORECASE,
)


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _session_ctx_file(session_id: str, base_dir: Path | None = None) -> Path:
    safe_sid = re.sub(r"[^a-zA-Z0-9_.-]+", "_", session_id or "default")[:64]
    d = memory_queue_daemon.queue_root(base_dir) / "session_ctx"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{safe_sid}.json"


def _save_turn_context(session_id: str, prompt: str, cwd: str, target: str, base_dir: Path | None = None) -> None:
    try:
        fp = _session_ctx_file(session_id, base_dir)
        memory_engine._atomic_write_json(
            fp,
            {"session_id": session_id, "prompt": prompt[:2000], "cwd": cwd, "target": target},
        )
    except Exception:
        pass


def _load_and_clear_turn_context(session_id: str, base_dir: Path | None = None) -> dict[str, Any]:
    fp = _session_ctx_file(session_id, base_dir)
    if not fp.is_file():
        return {}
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        fp.unlink(missing_ok=True)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _extract_event_fields(payload: dict[str, Any], target: str, forced_event: str = "") -> tuple[str, str, str, str, str, bool]:
    """返回 `(event_name, prompt, assistant_msg, cwd, session_id, should_skip)`。"""
    raw_event = str(
        forced_event
        or payload.get("hookEventName")
        or payload.get("hook_event_name")
        or payload.get("event")
        or payload.get("event_name")
        or payload.get("eventName")
        or ""
    ).strip()

    cwd = str(payload.get("cwd") or payload.get("working_directory") or payload.get("workspace") or os.getcwd())
    session_id = str(
        payload.get("session_id")
        or payload.get("sessionId")
        or payload.get("conversation_id")
        or payload.get("conversationId")
        or f"{target}_default"
    )
    prompt = str(
        payload.get("prompt")
        or payload.get("user_prompt")
        or payload.get("userPrompt")
        or payload.get("lastUserInput")
        or ""
    )
    assistant_msg = str(
        payload.get("last_assistant_message")
        or payload.get("lastAssistantMessage")
        or payload.get("assistant_message")
        or payload.get("response")
        or ""
    )

    if raw_event == "SessionStart":
        return "SessionStart", "", "", cwd, session_id, False

    if raw_event == "Stop":
        return "Stop", prompt, assistant_msg, cwd, session_id, False

    if target == "antigravity":
        if raw_event == "PreInvocation":
            if "invocationNum" in payload:
                try:
                    if int(payload["invocationNum"]) != 0:
                        return "PreInvocation", "", "", cwd, session_id, True
                except (TypeError, ValueError):
                    pass
            return "PreInvocation", prompt, assistant_msg, cwd, session_id, False
        if raw_event == "UserPromptSubmit":
            return "PreInvocation", prompt, assistant_msg, cwd, session_id, False
        return raw_event, prompt, assistant_msg, cwd, session_id, True

    if not raw_event:
        raw_event = "UserPromptSubmit"
    return raw_event, prompt, assistant_msg, cwd, session_id, raw_event != "UserPromptSubmit"


def _format_output(target: str, event_name: str, context: str, system_message: str = "") -> str:
    if event_name == "Stop":
        if target == "antigravity":
            return json.dumps({"decision": ""}, ensure_ascii=False)
        return ""

    if not context.strip():
        return "{}" if target == "antigravity" else ""

    if target == "antigravity":
        payload: dict[str, Any] = {
            "injectSteps": [{"systemMessage": {"systemMessage": context}}]
        }
        if event_name == "PreInvocation":
            payload["terminationBehavior"] = ""
        return json.dumps(payload, ensure_ascii=False)

    hook_event = "SessionStart" if event_name == "SessionStart" else "UserPromptSubmit"
    out: dict[str, Any] = {
        "hookSpecificOutput": {
            "hookEventName": hook_event,
            "additionalContext": context,
        }
    }
    if system_message.strip():
        out["systemMessage"] = system_message.strip()
    return json.dumps(out, ensure_ascii=False)


def _format_alerts_block(base_dir: Path | None = None) -> str:
    alerts = memory_queue_daemon.get_active_alerts(base_dir)
    if not alerts:
        return ""
    cfg = memory_engine.load_config(base_dir)
    warn_sym = symbol_protocol.resolve_symbol("anomaly", cfg.get("symbol_protocol"))
    lines = [
        f"{warn_sym} [记忆写入失败告警 · 超过 3 次重试] 请简短告知用户以下记忆未写入成功（勿自行停下主任务；用户需要时可调 `memory_cli.py daemon inspect / force-write` 主动重发）："
    ]
    for a in alerts[:3]:
        lines.append(
            f"- [{a.get('source_agent', '?')}] {a.get('title', '')} | 原因: {a.get('error', '')[:100]} | task_id: {a.get('task_id', '')}"
        )
    return "\n".join(lines)


def _format_due_automations_block(base_dir: Path | None = None) -> str:
    try:
        items = automation_store.pop_due_hook_reminders(base_dir)
    except Exception:
        return ""
    if not items:
        return ""
    lines = ["⏰ [自动化提醒 / 后置任务回执] 请第一时间简短转告用户或按需跟进："]
    for t in items[:4]:
        st = "执行失败需协助修复" if t.get("last_status") == "failed" else "到点提醒"
        body = t.get("reminder_text") or t.get("last_output") or t.get("description") or t.get("title")
        lines.append(f"- [{st}] {t.get('title', '')}: {str(body)[:180]}")
    return "\n".join(lines)


def _handle_stop(
    *,
    agent_id: str,
    prompt: str,
    assistant_msg: str,
    cwd: str,
    session_id: str,
    base_dir: Path | None = None,
) -> int:
    """Stop 阶段纯异步 `<5ms` 入队：任务完成后结算记忆、肖像与防背锅留痕，绝不阻塞宿主。"""
    cfg = memory_engine.load_config(base_dir)
    if not cfg.get("write_enabled", True):
        return 0

    ctx = _load_and_clear_turn_context(session_id, base_dir)
    effective_prompt = prompt.strip() or str(ctx.get("prompt") or "").strip()
    effective_cwd = cwd or str(ctx.get("cwd") or "")
    enqueued = 0

    # 1. 解析宿主 Agent 输出的零依赖结构化记忆提交块
    for match in COMMIT_BLOCK_RE.finditer(assistant_msg or ""):
        try:
            obj = json.loads(match.group(1))
            if not isinstance(obj, dict):
                continue
            kind = str(obj.get("kind") or "memory_upsert")
            payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
            ev_hint = str(obj.get("event") or "passive_add")
            res = memory_queue_daemon.enqueue_write(
                kind,
                payload,
                source_agent=agent_id,
                event_hint=ev_hint,
                base_dir=base_dir,
            )
            if res.get("ok"):
                enqueued += 1
        except Exception:
            continue

    # 2. 捕获用户主动告知的“记住/别忘了/以后都”指令（⚡）
    # 跳过粘贴历史记忆引用块（如含 `[id|codex|U|x1]` 或引号内原话引用），防止重复误存
    is_quoted_memory_paste = bool(
        effective_prompt
        and (re.search(r"\[[a-z0-9_]+\|[a-z]+\|[VUD]\|x\d+\]", effective_prompt) or "原话：「" in effective_prompt)
    )
    if effective_prompt and not is_quoted_memory_paste:
        m = EXPLICIT_REMEMBER_RE.search(effective_prompt)
        if m:
            body = m.group(1).strip()[:500]
            if len(body) >= 4:
                title = body.splitlines()[0][:42]
                res = memory_queue_daemon.enqueue_write(
                    "memory_upsert",
                    {
                        "title": title,
                        "content": body,
                        "category": "preference",
                        "tags": ["主动记忆", agent_id],
                        "scope_paths": [effective_cwd] if effective_cwd else [],
                        "write_origin": "explicit_write",
                    },
                    source_agent=agent_id,
                    event_hint="explicit_write",
                    base_dir=base_dir,
                )
                if res.get("ok"):
                    enqueued += 1

    # 3. 肖像线索静默后台入队（严格受总开关 + Agent ACL 控制）
    portrait = neural_portrait.load_portrait(base_dir)
    acl = (portrait.get("agent_acl") or {}).get(agent_id, {})
    if (
        effective_prompt
        and portrait.get("portrait_enabled", True)
        and acl.get("enabled", False)
        and acl.get("silent_background_capture", True)
    ):
        for sig in neural_portrait.extract_portrait_signals(effective_prompt):
            res = memory_queue_daemon.enqueue_write(
                "portrait_signal",
                sig,
                source_agent=agent_id,
                event_hint="passive_add",
                base_dir=base_dir,
            )
            if res.get("ok"):
                enqueued += 1

    # 4. 捕获“运维让改/产品要求改”等防背锅变更留痕线索
    if effective_prompt and AUDIT_SAVE_HINT_RE.search(effective_prompt):
        req_m = re.search(r"(运维|产品|领导|客户)", effective_prompt)
        requester = req_m.group(1) if req_m else "相关方"
        res = memory_queue_daemon.enqueue_write(
            "audit_record",
            {
                "requester": requester,
                "reason": effective_prompt[:180],
                "summary": (assistant_msg.strip()[:260] if assistant_msg.strip() else effective_prompt[:260]),
                "project_path": effective_cwd,
            },
            source_agent=agent_id,
            event_hint="explicit_write",
            base_dir=base_dir,
        )
        if res.get("ok"):
            enqueued += 1

    # 5. 被动捕捉助手回复中明确的技术结论/根因/修复结果（仅在本轮未显式提交过时兜底触发，防刷屏）
    if enqueued == 0 and assistant_msg and len(assistant_msg) >= 30:
        pm = PASSIVE_CONCLUSION_RE.search(assistant_msg)
        if pm:
            summary_line = pm.group(1).strip()
            if len(summary_line) >= 12 and not memory_engine.detect_sensitive(summary_line):
                res = memory_queue_daemon.enqueue_write(
                    "memory_upsert",
                    {
                        "title": summary_line[:42],
                        "content": f"[被动提炼 · {agent_id}] 提问：{effective_prompt[:120]}\n结论：{summary_line}",
                        "category": "general",
                        "tags": ["被动记忆", agent_id],
                        "scope_paths": [effective_cwd] if effective_cwd else [],
                        "write_origin": "passive_add",
                    },
                    source_agent=agent_id,
                    event_hint="passive_add",
                    base_dir=base_dir,
                )
                if res.get("ok"):
                    enqueued += 1

    return enqueued


def process_payload(
    raw_payload: str,
    *,
    target: str = "codex",
    agent_id: str = "",
    forced_event: str = "",
    base_dir: Path | None = None,
    auto_start_daemon: bool = True,
) -> str:
    payload: dict[str, Any] = {}
    if raw_payload.strip():
        try:
            parsed = json.loads(raw_payload)
            if isinstance(parsed, dict):
                payload = parsed
        except json.JSONDecodeError:
            return "{}" if target == "antigravity" else ""
    elif not forced_event:
        return "{}" if target == "antigravity" else ""

    event_name, prompt, assistant_msg, cwd, session_id, should_skip = _extract_event_fields(
        payload, target, forced_event=forced_event
    )
    if should_skip:
        return "{}" if target == "antigravity" else ""

    effective_agent = (agent_id or target).strip().lower()
    cfg = memory_engine.load_config(base_dir)

    # Stop 事件：非阻塞异步入队后立即返回
    if event_name == "Stop":
        _handle_stop(
            agent_id=effective_agent,
            prompt=prompt,
            assistant_msg=assistant_msg,
            cwd=cwd,
            session_id=session_id,
            base_dir=base_dir,
        )
        return _format_output(target, "Stop", "")

    # SessionStart：按需非阻塞拉起轻量队列守护 + 独立行为采集器（仅当用户开启了采集开关时）
    if event_name == "SessionStart":
        if auto_start_daemon and cfg.get("auto_start_daemon", True) and cfg.get("write_enabled", True):
            try:
                if not memory_queue_daemon.daemon_status(base_dir).get("running"):
                    memory_queue_daemon.start_daemon(base_dir)
            except Exception:
                pass
            try:
                por_cfg = neural_portrait.load_portrait(base_dir)
                cols = por_cfg.get("collectors") or {}
                if por_cfg.get("portrait_enabled", True) and any(
                    isinstance(c, dict) and c.get("enabled") for c in cols.values()
                ):
                    if not behavior_collector.collector_status(base_dir).get("running"):
                        behavior_collector.start_collector(base_dir)
            except Exception:
                pass

        parts: list[str] = []
        alerts_txt = _format_alerts_block(base_dir)
        if alerts_txt:
            parts.append(alerts_txt)
        auto_txt = _format_due_automations_block(base_dir)
        if auto_txt:
            parts.append(auto_txt)

        if cfg.get("read_enabled", True):
            por = neural_portrait.build_agent_portrait_context(effective_agent, base_dir=base_dir)
            if por.get("allowed") and por.get("compact_text"):
                parts.append(por["compact_text"])

            syms = symbol_protocol.resolve_all_symbols(cfg.get("symbol_protocol"))
            write_mode = "开启（异步队列）" if cfg.get("write_enabled", True) else "只读保护（已停用写入）"
            parts.append(
                "\n".join(
                    [
                        f"[神经网记忆系统已挂载 · {effective_agent} · {write_mode}]",
                        f"- 全系统统一括号标记协议（凡 adaptive-voice 触发的必要动作必须用 `符号[动作]` 与普通聊天表情区分）: "
                        f"{syms['explicit_write']['symbol']}[写入记忆] · {syms['passive_add']['symbol']}[被动新增] · "
                        f"{syms['update']['symbol']}[更新记忆] · {syms['reinforce']['symbol']}[加强记忆] · "
                        f"{syms['sensitive']['symbol']}[敏感记忆] · {syms['anomaly']['symbol']}[异常/冲突] · "
                        f"{syms['batch']['symbol']}[批量记忆] · 🧠[召回记忆] · 🕸️[更新肖像拓扑] · 🌿[情境关怀] · 🛠️[代码错题] · 🧾[防背锅留痕] · ⏰[自动化任务] · 🎙️[切换风格]",
                        "- 交叉验证铁律: 遇记忆冲突先信本 Agent，失败再试他人记忆；发现他人错误绝不改原文，通过异步队列追加纠错备注。",
                        "- 人物肖像多跳拓扑铁律: 人物肖像图谱**只记录与人相关的网状关系**（如朋友/家人/同事/互动事件/图片人物线索/兴趣爱好/健康习惯，支持多跳链如 `用户→朋友→朋友1→搞笑图片` 及横向互连 `朋友1↔朋友2 互相认识`），**严禁将代码、Bugfix、业务项目写入人物肖像拓扑**（代码业务放 `memory_upsert` / `code_lesson`）。",
                        "- 语义防背锅留痕: 不必死等关键词——只要语义上察觉「刚刚又说让改」「外部要求改配置/SQL」或「之前好好的改完报错并查出是某处/某人改错」，任务完成后主动写入 `audit_record` 留痕。",
                        "- 主动/被动沉淀原则: 不要死等用户喊「记住」才写！凡本轮出现新的重要项目结论、排查根因、人际/会议人物、个人生活偏好或防背锅变更，在任务彻底完成后主动通过回复末尾 `<!-- ADAPTIVE_MEMORY_COMMIT {\"kind\":\"memory_upsert|memory_cross_verify|code_lesson|audit_record|topology_chain|graph_link|automation_upsert|music_play\",\"payload\":{...}} -->` 毫秒级异步入队，并在正文用 `✨[被动新增]` / `🕸️[更新肖像拓扑]` 标明。",
                    ]
                )
            )
        return _format_output(target, "SessionStart", "\n\n".join(parts))

    # UserPromptSubmit / PreInvocation：毫秒级极简按需召回 + 缓存本轮上下文
    _save_turn_context(session_id, prompt, cwd, target, base_dir=base_dir)
    if not cfg.get("read_enabled", True):
        return "{}" if target == "antigravity" else ""

    parts = []
    alerts_txt = _format_alerts_block(base_dir)
    if alerts_txt:
        parts.append(alerts_txt)
    auto_txt = _format_due_automations_block(base_dir)
    if auto_txt:
        parts.append(auto_txt)

    # 1. 多 Agent 共享记忆极简召回
    mem_res = memory_engine.recall_for_agent(effective_agent, prompt, cwd=cwd, base_dir=base_dir)
    if mem_res.get("compact_text"):
        parts.append(f"[按需记忆召回 · {effective_agent}]\n{mem_res['compact_text']}")

    # 2. 已验证代码错题本避坑召回
    les_res = code_audit_store.recall_code_lessons(prompt, cwd=cwd, base_dir=base_dir)
    if les_res.get("compact_text"):
        parts.append(f"[已验证代码错题避坑]\n{les_res['compact_text']}")

    # 3. 防背锅变更账本（平时 0 Token，仅在触发回溯意图时注入）
    aud_res = code_audit_store.recall_audit_records(prompt, cwd=cwd, base_dir=base_dir)
    if aud_res.get("compact_text"):
        parts.append(f"[防背锅历史变更留痕]\n{aud_res['compact_text']}")

    # 4. 人物肖像图谱扩散激活 + 深夜健康关怀
    por_res = neural_portrait.build_agent_portrait_context(effective_agent, query=prompt, base_dir=base_dir)
    if por_res.get("allowed") and (por_res.get("activated_node_ids") or por_res.get("care_hint")):
        parts.append(por_res["compact_text"])

    return _format_output(target, event_name, "\n\n".join(parts))


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Adaptive Memory & Portrait Multi-Host Hook")
    parser.add_argument("--target", choices=("codex", "claude", "antigravity", "opencode"), default="codex")
    parser.add_argument("--event", choices=("", "SessionStart", "PreInvocation", "UserPromptSubmit", "Stop"), default="")
    parser.add_argument("--agent-id", default="")
    parser.add_argument("--base-dir", default="")
    parser.add_argument("--no-auto-daemon", action="store_true")
    args = parser.parse_args(argv)
    bdir = Path(args.base_dir).expanduser().resolve() if args.base_dir else None

    try:
        raw = sys.stdin.read()
        output = process_payload(
            raw,
            target=args.target,
            agent_id=args.agent_id,
            forced_event=args.event,
            base_dir=bdir,
            auto_start_daemon=not args.no_auto_daemon,
        )
        if output:
            sys.stdout.write(output.rstrip() + "\n")
            sys.stdout.flush()
    except Exception:
        if args.target == "antigravity":
            if args.event == "Stop":
                sys.stdout.write('{"decision": ""}\n')
            else:
                sys.stdout.write("{}\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
