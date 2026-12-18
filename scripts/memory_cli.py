#!/usr/bin/env python3
"""便携神经网记忆与人物肖像 CLI（零 MCP、零数据库、非阻塞异步入队）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts import (  # noqa: E402
    code_audit_store,
    memory_engine,
    memory_queue_daemon,
    neural_portrait,
    symbol_protocol,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Adaptive Memory & Portrait CLI")
    parser.add_argument("--base-dir", default="", help="自定义记忆目录")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # 1. 非阻塞异步入队（任何 Agent 可调用，<5ms 返回）
    p_enq = sub.add_parser("enqueue", help="将记忆/错题/审计/肖像写入异步队列")
    p_enq.add_argument(
        "--kind",
        required=True,
        choices=[
            "memory_upsert",
            "memory_cross_verify",
            "portrait_signal",
            "topology_chain",
            "music_play",
            "graph_link",
            "code_lesson",
            "audit_record",
            "automation_upsert",
            "batch_items",
        ],
    )
    p_enq.add_argument("--agent", default="manual", help="来源 Agent（claude/codex/antigravity/opencode/manual）")
    p_enq.add_argument("--event", default="explicit_write", help="写入类型提示（explicit_write/passive_add/update/reinforce/batch）")
    p_enq.add_argument("--json", dest="json_payload", default="", help="JSON 格式的 payload（为空则从 stdin 读取）")
    p_enq.add_argument("--flush", action="store_true", help="入队后立即执行一次队列消费（测试/同步用）")

    # 2. 按需极简召回
    p_rec = sub.add_parser("recall", help="按 Agent + 目录 + 查询词执行极简压缩召回")
    p_rec.add_argument("--agent", default="codex")
    p_rec.add_argument("--query", default="")
    p_rec.add_argument("--cwd", default="")
    p_rec.add_argument("--top-k", type=int, default=5)
    p_rec.add_argument("--include-audit", action="store_true")

    # 3. 守护与队列管理
    p_d = sub.add_parser("daemon", help="管理异步写入队列守护")
    p_d.add_argument(
        "action",
        choices=["status", "start", "stop", "flush", "inspect", "force-write", "alerts", "ack-alerts", "requeue-failed"],
    )
    p_d.add_argument("--task-id", default="", help="配合 force-write 指定任务 ID")
    p_d.add_argument("--allow-sensitive", action="store_true", help="配合 force-write 允许写入敏感内容")

    # 4. 打开独立 Web 管理台
    p_w = sub.add_parser("web", help="启动独立双栏 Web 管理控制台（打开即启，关闭即停）")
    p_w.add_argument("--port", type=int, default=0)
    p_w.add_argument("--no-browser", action="store_true")

    args = parser.parse_args(argv)
    bdir = Path(args.base_dir).expanduser().resolve() if args.base_dir else None

    if args.cmd == "enqueue":
        raw_txt = args.json_payload.strip() if args.json_payload else sys.stdin.read().strip()
        payload = json.loads(raw_txt) if raw_txt else {}
        res = memory_queue_daemon.enqueue_write(
            args.kind,
            payload,
            source_agent=args.agent,
            event_hint=args.event,
            base_dir=bdir,
        )
        if args.flush and res.get("ok"):
            res["flush"] = memory_queue_daemon.process_queue_once(bdir)
        cfg = memory_engine.load_config(bdir)
        sym = symbol_protocol.resolve_symbol(args.event, cfg.get("symbol_protocol"))
        res["symbol"] = sym
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if args.cmd == "recall":
        mem = memory_engine.recall_for_agent(args.agent, args.query, cwd=args.cwd, top_k=args.top_k, base_dir=bdir)
        les = code_audit_store.recall_code_lessons(args.query, cwd=args.cwd, base_dir=bdir)
        aud = code_audit_store.recall_audit_records(args.query, cwd=args.cwd, force=args.include_audit, base_dir=bdir)
        por = neural_portrait.build_agent_portrait_context(args.agent, query=args.query, base_dir=bdir)
        print(
            json.dumps(
                {
                    "memory": mem,
                    "code_lessons": les,
                    "audit": aud,
                    "portrait": por,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.cmd == "daemon":
        if args.action == "status":
            out = memory_queue_daemon.daemon_status(bdir)
        elif args.action == "start":
            out = memory_queue_daemon.start_daemon(bdir)
        elif args.action == "stop":
            out = memory_queue_daemon.stop_daemon(bdir)
        elif args.action == "flush":
            out = memory_queue_daemon.process_queue_once(bdir)
        elif args.action == "inspect":
            out = memory_queue_daemon.inspect_queues(bdir)
        elif args.action == "force-write":
            out = memory_queue_daemon.force_consume_task(
                args.task_id, allow_sensitive=bool(args.allow_sensitive), base_dir=bdir
            )
        elif args.action == "alerts":
            out = {"alerts": memory_queue_daemon.get_active_alerts(bdir)}
        elif args.action == "ack-alerts":
            out = {"acknowledged": memory_queue_daemon.acknowledge_alerts(base_dir=bdir)}
        else:
            out = {"requeued": memory_queue_daemon.requeue_dead_letters(base_dir=bdir)}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "web":
        from scripts import memory_web_server

        memory_web_server.run_web_console(
            base_dir=bdir,
            port=args.port,
            open_browser=not args.no_browser,
        )
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
