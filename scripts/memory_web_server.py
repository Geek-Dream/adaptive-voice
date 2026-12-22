#!/usr/bin/env python3
"""独立双栏 Web 管理控制台 HTTP 服务（打开即启，关闭即停，仅监听 127.0.0.1）。"""
from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

try:
    from scripts import (
        automation_store,
        behavior_collector,
        code_audit_store,
        memory_engine,
        memory_installer,
        memory_queue_daemon,
        memory_web_ui,
        neural_portrait,
        symbol_protocol,
    )
except ImportError:
    import automation_store  # type: ignore[no-redef]
    import behavior_collector  # type: ignore[no-redef]
    import code_audit_store  # type: ignore[no-redef]
    import memory_engine  # type: ignore[no-redef]
    import memory_installer  # type: ignore[no-redef]
    import memory_queue_daemon  # type: ignore[no-redef]
    import memory_web_ui  # type: ignore[no-redef]
    import neural_portrait  # type: ignore[no-redef]
    import symbol_protocol  # type: ignore[no-redef]


def build_snapshot(base_dir: Path | None = None) -> dict[str, Any]:
    """汇总 Web 控制台首屏所需的全量状态。"""
    root = neural_portrait.ensure_portrait_store(base_dir)
    cfg = memory_engine.load_config(root)
    portrait = neural_portrait.load_portrait(root)
    graph = neural_portrait.load_graph(root)
    daemon = memory_queue_daemon.daemon_status(root)
    agents = memory_engine.list_agent_memory_status(base_dir=root)
    return {
        "config": cfg,
        "symbols": symbol_protocol.resolve_all_symbols(cfg.get("symbol_protocol")),
        "portrait": portrait,
        "graph": graph,
        "daemon": daemon,
        "collector": behavior_collector.collector_status(root),
        "agents": agents,
        "automations": automation_store.load_automations(root),
        "install_status": memory_installer.get_install_status(base_dir=root),
        "counts": {
            "memories": len(memory_engine.load_items(root)),
            "trash": len(memory_engine.load_trash(root)),
            "lessons": len(code_audit_store.list_code_lessons(limit=500, base_dir=root)),
            "audits": len(code_audit_store.list_audit_records(limit=500, base_dir=root)),
            "automations": len(automation_store.load_automations(root)),
            "nodes": len(graph.get("nodes") or []),
            "edges": len(graph.get("edges") or []),
            "alerts": len(daemon.get("active_alerts") or []),
        },
    }


def create_server(
    *,
    base_dir: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 0,
    on_close: Callable[[], None] | None = None,
) -> ThreadingHTTPServer:
    """创建本地 Web HTTP 服务器（支持测试直接注入 base_dir 与 port=0 随机端口）。"""
    root = neural_portrait.ensure_portrait_store(base_dir)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send(self, payload: Any, status: int = 200, content_type: str = "application/json; charset=utf-8") -> None:
            if isinstance(payload, str):
                body = payload.encode("utf-8")
            else:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            if not raw.strip():
                return {}
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            try:
                if parsed.path == "/":
                    html = memory_web_ui.render_page(build_snapshot(root))
                    self._send(html, content_type="text/html; charset=utf-8")
                elif parsed.path == "/api/snapshot":
                    self._send(build_snapshot(root))
                elif parsed.path == "/api/memory":
                    res = memory_engine.list_items(
                        query=qs.get("q", [""])[0],
                        category=qs.get("category", [""])[0],
                        tag=qs.get("tag", [""])[0],
                        agent=qs.get("agent", [""])[0],
                        verification_status=qs.get("status", [""])[0],
                        privacy_level=qs.get("privacy", [""])[0],
                        enabled_only=qs.get("enabled_only", [""])[0] in {"1", "true"},
                        page=int(qs.get("page", ["1"])[0] or 1),
                        page_size=int(qs.get("page_size", ["12"])[0] or 12),
                        base_dir=root,
                    )
                    self._send(res)
                elif parsed.path == "/api/memory/trash":
                    self._send({"items": memory_engine.load_trash(root)})
                elif parsed.path == "/api/memory/export":
                    inc = qs.get("include_trash", [""])[0] in {"1", "true"}
                    self._send(memory_engine.export_bundle(include_trash=inc, base_dir=root))
                elif parsed.path == "/api/portrait":
                    self._send({"portrait": neural_portrait.load_portrait(root), "graph": neural_portrait.load_graph(root)})
                elif parsed.path == "/api/graph":
                    self._send(neural_portrait.load_graph(root))
                elif parsed.path == "/api/lessons":
                    items = code_audit_store.list_code_lessons(
                        query=qs.get("q", [""])[0],
                        verified_only=qs.get("verified_only", [""])[0] in {"1", "true"},
                        base_dir=root,
                    )
                    self._send({"items": items})
                elif parsed.path == "/api/audits":
                    items = code_audit_store.list_audit_records(
                        query=qs.get("q", [""])[0],
                        requester=qs.get("requester", [""])[0],
                        date_prefix=qs.get("date", [""])[0],
                        base_dir=root,
                    )
                    self._send({"items": items})
                elif parsed.path == "/api/daemon":
                    self._send({
                        "daemon": memory_queue_daemon.daemon_status(root),
                        "dead_letters": memory_queue_daemon.list_dead_letters(root),
                        "queues": memory_queue_daemon.inspect_queues(root),
                        "config": memory_engine.load_config(root),
                        "symbols": symbol_protocol.resolve_all_symbols(memory_engine.load_config(root).get("symbol_protocol")),
                    })
                elif parsed.path == "/api/queue/inspect":
                    self._send({
                        "daemon": memory_queue_daemon.daemon_status(root),
                        "queues": memory_queue_daemon.inspect_queues(root),
                    })
                elif parsed.path == "/api/automations":
                    self._send({"items": automation_store.load_automations(root)})
                elif parsed.path == "/api/hooks/diagnose":
                    dry = qs.get("dry_run", [""])[0] in {"1", "true"}
                    self._send({"diagnostics": memory_installer.diagnose_all_hooks(base_dir=root, run_dry_check=dry)})
                else:
                    self._send({"error": f"未知路径：{parsed.path}"}, status=404)
            except Exception as exc:
                self._send({"error": str(exc)}, status=400)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                data = self._body()
                if parsed.path == "/api/memory":
                    item = memory_engine.upsert_item(data, base_dir=root)
                    self._send({"ok": True, "item": item})
                elif parsed.path == "/api/memory/patch":
                    item = memory_engine.patch_item(str(data.get("id") or ""), data, base_dir=root)
                    self._send({"ok": True, "item": item})
                elif parsed.path == "/api/memory/cross-verify":
                    res = memory_engine.cross_verify_memory(
                        acting_agent=str(data.get("acting_agent") or "manual"),
                        verified_item_id=data.get("verified_item_id"),
                        wrong_item_ids=data.get("wrong_item_ids") or [],
                        correct_title=str(data.get("correct_title") or ""),
                        correct_content=str(data.get("correct_content") or ""),
                        note=str(data.get("note") or ""),
                        category=str(data.get("category") or "general"),
                        tags=data.get("tags"),
                        base_dir=root,
                    )
                    self._send(res)
                elif parsed.path == "/api/memory/delete":
                    ids = data.get("ids") if isinstance(data.get("ids"), list) else [str(data.get("id") or "")]
                    moved = memory_engine.soft_delete_items(ids, base_dir=root)
                    self._send({"ok": moved > 0, "moved": moved})
                elif parsed.path == "/api/memory/trash/restore":
                    ids = data.get("ids") if isinstance(data.get("ids"), list) else [str(data.get("id") or "")]
                    restored = memory_engine.restore_trash_items(ids, base_dir=root)
                    self._send({"ok": restored > 0, "restored": restored})
                elif parsed.path == "/api/memory/trash/purge":
                    ids = None if data.get("all") else (data.get("ids") if isinstance(data.get("ids"), list) else [str(data.get("id") or "")])
                    purged = memory_engine.purge_trash_items(ids, base_dir=root)
                    self._send({"ok": True, "purged": purged})
                elif parsed.path == "/api/memory/import":
                    bundle = data.get("bundle") if isinstance(data.get("bundle"), dict) else data
                    mode = str(data.get("mode") or "merge")
                    res = memory_engine.import_bundle(bundle, mode=mode, base_dir=root)
                    self._send({"ok": True, **res})
                elif parsed.path == "/api/portrait":
                    updated = neural_portrait.save_portrait(data, base_dir=root)
                    # 若有采集开关开启，自动按需启动独立隔离采集器；全关时自动停止
                    cols = updated.get("collectors") or {}
                    any_on = updated.get("portrait_enabled", True) and any(
                        isinstance(c, dict) and c.get("enabled") for c in cols.values()
                    )
                    if "collectors" in data or "portrait_enabled" in data:
                        try:
                            if any_on and not behavior_collector.collector_status(root).get("running"):
                                behavior_collector.start_collector(root)
                            elif not any_on and behavior_collector.collector_status(root).get("running"):
                                behavior_collector.stop_collector(root)
                        except Exception:
                            pass
                    self._send({
                        "ok": True,
                        "portrait": updated,
                        "collector": behavior_collector.collector_status(root),
                    })
                elif parsed.path == "/api/collector/control":
                    action = str(data.get("action") or "status")
                    if action == "start":
                        res = behavior_collector.start_collector(root)
                    elif action == "stop":
                        res = behavior_collector.stop_collector(root)
                    elif action == "once":
                        behavior_collector.collect_once(root)
                        res = behavior_collector.collector_status(root)
                    else:
                        res = behavior_collector.collector_status(root)
                    self._send({"ok": True, "collector": res})
                elif parsed.path == "/api/portrait/music":
                    track = neural_portrait.record_music_play(
                        str(data.get("title") or ""),
                        artist=str(data.get("artist") or ""),
                        player=str(data.get("player") or ""),
                        mood_tags=data.get("mood_tags"),
                        increment=int(data.get("increment") or 1),
                        base_dir=root,
                    )
                    self._send({
                        "ok": True,
                        "track": track,
                        "portrait": neural_portrait.load_portrait(root),
                        "graph": neural_portrait.load_graph(root),
                    })
                elif parsed.path == "/api/graph/chain":
                    nodes_spec = data.get("nodes") if isinstance(data.get("nodes"), list) else []
                    cross_links = data.get("cross_links") if isinstance(data.get("cross_links"), list) else []
                    res = neural_portrait.upsert_topology_chain(nodes_spec, cross_links=cross_links, base_dir=root)
                    self._send({"ok": True, **res})
                elif parsed.path == "/api/graph/purge-business":
                    res = neural_portrait.purge_non_portrait_nodes(base_dir=root)
                    self._send({"ok": True, **res})
                elif parsed.path == "/api/portrait/music/delete":
                    ok = neural_portrait.delete_music_track(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": ok, "portrait": neural_portrait.load_portrait(root)})
                elif parsed.path == "/api/graph/node":
                    res = neural_portrait.upsert_graph_node(
                        label=str(data.get("label") or ""),
                        kind=str(data.get("kind") or "event"),
                        level=str(data.get("level") or "L1"),
                        summary=str(data.get("summary") or ""),
                        node_id=str(data.get("id") or ""),
                        link_to=str(data.get("link_to") or "node_user_self"),
                        relation=str(data.get("relation") or "相关于"),
                        base_dir=root,
                    )
                    self._send({"ok": True, **res, "graph": neural_portrait.load_graph(root)})
                elif parsed.path == "/api/graph/edge":
                    edge = neural_portrait.link_graph_nodes(
                        str(data.get("source") or ""),
                        str(data.get("target") or ""),
                        str(data.get("relation") or "关联"),
                        weight=float(data.get("weight") or 2.0),
                        base_dir=root,
                    )
                    self._send({"ok": True, "edge": edge, "graph": neural_portrait.load_graph(root)})
                elif parsed.path == "/api/graph/delete-node":
                    ok = neural_portrait.delete_graph_node(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": ok, "graph": neural_portrait.load_graph(root)})
                elif parsed.path == "/api/graph/delete-edge":
                    ok = neural_portrait.delete_graph_edge(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": ok, "graph": neural_portrait.load_graph(root)})
                elif parsed.path == "/api/lessons":
                    item = code_audit_store.upsert_code_lesson(data, base_dir=root)
                    self._send({"ok": True, "item": item})
                elif parsed.path == "/api/lessons/delete":
                    ok = code_audit_store.delete_code_lesson(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": ok})
                elif parsed.path == "/api/audits":
                    rec = code_audit_store.append_audit_record(data, base_dir=root)
                    self._send({"ok": True, "item": rec})
                elif parsed.path == "/api/audits/delete":
                    ok = code_audit_store.delete_audit_record(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": ok})
                elif parsed.path == "/api/config":
                    cfg = memory_engine.save_config(data, base_dir=root)
                    self._send({
                        "ok": True,
                        "config": cfg,
                        "symbols": symbol_protocol.resolve_all_symbols(cfg.get("symbol_protocol")),
                    })
                elif parsed.path == "/api/daemon/control":
                    action = str(data.get("action") or "status")
                    if action == "start":
                        res = memory_queue_daemon.start_daemon(root)
                    elif action == "stop":
                        res = memory_queue_daemon.stop_daemon(root)
                    elif action == "flush":
                        res = {
                            "flush": memory_queue_daemon.process_queue_once(root),
                            "daemon": memory_queue_daemon.daemon_status(root),
                        }
                    elif action == "requeue":
                        cnt = memory_queue_daemon.requeue_dead_letters(data.get("task_ids"), base_dir=root)
                        res = {"requeued": cnt, "daemon": memory_queue_daemon.daemon_status(root)}
                    elif action == "ack_alerts":
                        cnt = memory_queue_daemon.acknowledge_alerts(data.get("alert_ids"), base_dir=root)
                        res = {"acknowledged": cnt, "daemon": memory_queue_daemon.daemon_status(root)}
                    else:
                        res = memory_queue_daemon.daemon_status(root)
                    self._send({"ok": True, **res})
                elif parsed.path == "/api/queue/requeue-one":
                    res = memory_queue_daemon.requeue_task(
                        str(data.get("task_id") or ""),
                        allow_sensitive=bool(data.get("allow_sensitive", False)),
                        base_dir=root,
                    )
                    res["queues"] = memory_queue_daemon.inspect_queues(root)
                    res["daemon"] = memory_queue_daemon.daemon_status(root)
                    self._send(res)
                elif parsed.path == "/api/queue/force-write":
                    res = memory_queue_daemon.force_consume_task(
                        str(data.get("task_id") or ""),
                        allow_sensitive=bool(data.get("allow_sensitive", False)),
                        base_dir=root,
                    )
                    res["queues"] = memory_queue_daemon.inspect_queues(root)
                    res["daemon"] = memory_queue_daemon.daemon_status(root)
                    self._send(res)
                elif parsed.path == "/api/queue/delete":
                    ok = memory_queue_daemon.delete_queue_task(str(data.get("task_id") or ""), base_dir=root)
                    self._send({
                        "ok": ok,
                        "queues": memory_queue_daemon.inspect_queues(root),
                        "daemon": memory_queue_daemon.daemon_status(root),
                    })
                elif parsed.path == "/api/automations/toggle":
                    task = automation_store.toggle_automation(
                        str(data.get("id") or ""),
                        bool(data.get("enabled", True)),
                        base_dir=root,
                    )
                    self._send({"ok": True, "item": task, "items": automation_store.load_automations(root)})
                elif parsed.path == "/api/automations/run":
                    task = automation_store.run_task_now(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": True, "item": task, "items": automation_store.load_automations(root)})
                elif parsed.path == "/api/automations/delete":
                    ok = automation_store.delete_automation(str(data.get("id") or ""), base_dir=root)
                    self._send({"ok": ok, "items": automation_store.load_automations(root)})
                elif parsed.path == "/api/install/setup":
                    targets = data.get("targets") if isinstance(data.get("targets"), list) else ["claude", "codex"]
                    start_d = bool(data.get("start_daemon", True))
                    res = memory_installer.install_memory_skill(
                        targets=[str(t).strip().lower() for t in targets if str(t).strip()],
                        base_dir=root,
                        start_daemon=start_d,
                    )
                    res["install_status"] = memory_installer.get_install_status(base_dir=root)
                    self._send(res)
                elif parsed.path == "/api/install/uninstall":
                    mode = str(data.get("mode") or "pause_write").strip().lower()
                    keep_read = bool(data.get("keep_read", True))
                    res = memory_installer.uninstall_memory_skill(mode, keep_read=keep_read, base_dir=root)
                    res["install_status"] = memory_installer.get_install_status(base_dir=root)
                    self._send(res)
                elif parsed.path == "/api/hooks/repair":
                    tgts = data.get("targets") if isinstance(data.get("targets"), list) else None
                    res = memory_installer.repair_host_hooks(targets=tgts, base_dir=root)
                    res["install_status"] = memory_installer.get_install_status(base_dir=root)
                    self._send(res)
                elif parsed.path == "/api/hooks/rewrite":
                    tgts = data.get("targets") if isinstance(data.get("targets"), list) else ["claude", "codex"]
                    res = memory_installer.rewrite_host_hooks(targets=tgts, base_dir=root)
                    res["install_status"] = memory_installer.get_install_status(base_dir=root)
                    self._send(res)
                elif parsed.path == "/api/hooks/delete":
                    tgts = data.get("targets") if isinstance(data.get("targets"), list) else None
                    res = memory_installer.delete_host_hooks(
                        targets=tgts,
                        write_only=bool(data.get("write_only", False)),
                        remove_protocol=bool(data.get("remove_protocol", False)),
                        base_dir=root,
                    )
                    res["install_status"] = memory_installer.get_install_status(base_dir=root)
                    self._send(res)
                elif parsed.path == "/api/agent/toggle":
                    res = memory_engine.toggle_agent_memory(
                        str(data.get("agent_id") or ""),
                        bool(data.get("enabled", True)),
                        base_dir=root,
                    )
                    self._send({"ok": True, "agent": res, "agents": memory_engine.list_agent_memory_status(base_dir=root)})
                elif parsed.path == "/api/close":
                    self._send({"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    if on_close:
                        on_close()
                else:
                    self._send({"error": f"未知路径：{parsed.path}"}, status=404)
            except Exception as exc:
                self._send({"error": str(exc)}, status=400)

    return ThreadingHTTPServer((host, port), Handler)


def run_web_console(
    *,
    base_dir: Path | None = None,
    port: int = 0,
    open_browser: bool = True,
) -> None:
    server = create_server(base_dir=base_dir, port=port)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"[Adaptive Memory Web] 已启动本地双栏工作台：{url}")
    print("[Adaptive Memory Web] 点击页面右上角「关闭服务」或按 Ctrl+C 即可退出（无常驻 Web 进程）。")
    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run_web_console()
