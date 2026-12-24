#!/usr/bin/env python3
"""神经网记忆与人物肖像系统全链路测试（队列/重试告警/交叉验证/肖像图谱/双账本/Web API/Hook/三档卸载）。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from hooks import adaptive_memory_hook  # noqa: E402
from scripts import (  # noqa: E402
    automation_store,
    behavior_collector,
    code_audit_store,
    memory_engine,
    memory_installer,
    memory_queue_daemon,
    memory_web_server,
    neural_portrait,
    symbol_protocol,
)


class WindowsAndProfileRegressionTests(unittest.TestCase):
    def test_new_profile_has_no_personal_defaults(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            portrait = neural_portrait.load_portrait(root)
            self.assertFalse(any(portrait["identity"].values()))
            self.assertEqual(portrait["health_profile"]["sleep_habits"], [])
            self.assertEqual(neural_portrait.load_graph(root)["nodes"][0]["label"], "用户本人")

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell")
    def test_generated_codex_hook_and_process_liveness(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "memory with spaces"
            command = memory_installer._format_hook_cmd("codex", "SessionStart", root)
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 command + " --no-auto-daemon"],
                input=b'{"hook_event_name":"SessionStart"}',
                capture_output=True, timeout=15,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout.decode("utf-8"))["hookSpecificOutput"]["hookEventName"], "SessionStart")
            child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
            try:
                self.assertTrue(memory_queue_daemon._pid_alive(child.pid))
                self.assertIsNone(child.poll())
            finally:
                child.terminate()
                child.wait(timeout=5)
            self.assertFalse(memory_queue_daemon._pid_alive(child.pid))


class SymbolProtocolTests(unittest.TestCase):
    def test_default_partial_and_bracket_all(self) -> None:
        # 1. 默认自定义 Emoji
        self.assertEqual(symbol_protocol.resolve_symbol("explicit_write", encoding="utf-8"), "⚡")
        self.assertEqual(symbol_protocol.resolve_symbol("passive_add", encoding="utf-8"), "✨")
        self.assertEqual(symbol_protocol.resolve_symbol("sensitive", encoding="utf-8"), "🔒")

        # 2. 部分降级：仅 reinforce 降级为 [^]，其余保持 Emoji
        cfg_partial = {"mode": "partial_fallback", "fallback_keys": ["reinforce"]}
        self.assertEqual(symbol_protocol.resolve_symbol("reinforce", cfg_partial), "[^]")
        self.assertEqual(symbol_protocol.resolve_symbol("explicit_write", cfg_partial, encoding="utf-8"), "⚡")

        # 3. 全部切换特殊符号 [...]
        cfg_all = {"mode": "bracket_all"}
        self.assertEqual(symbol_protocol.resolve_symbol("explicit_write", cfg_all), "[¤]")
        self.assertEqual(symbol_protocol.resolve_symbol("passive_add", cfg_all), "[+]")
        self.assertEqual(symbol_protocol.resolve_symbol("sensitive", cfg_all), "[!]")

        # 4. 编码不兼容自动降级为 [...]
        self.assertEqual(symbol_protocol.resolve_symbol("explicit_write", encoding="ascii"), "[¤]")

        # 5. 敏感叠加徽章
        badge = symbol_protocol.format_badge("explicit_write", "测试", is_sensitive=True, encoding="utf-8")
        self.assertIn("🔒", badge)
        self.assertIn("⚡", badge)


class CrossAgentMemoryTests(unittest.TestCase):
    def test_cross_agent_verification_preserves_peer_original(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            memory_engine.save_config({"privacy_record_sensitive": True}, base_dir=root)

            # Codex 记 123（对），Claude 记 321（错），Antigravity 记 999（错）
            codex_item = memory_engine.upsert_item(
                {
                    "title": "测试环境登录密码",
                    "content": "测试环境密码是 123",
                    "source_agent": "codex",
                    "tags": ["测试环境", "密码"],
                    "allow_sensitive": True,
                },
                base_dir=root,
            )
            claude_item = memory_engine.upsert_item(
                {
                    "title": "测试环境登录密码",
                    "content": "测试环境密码是 321",
                    "source_agent": "claude",
                    "tags": ["测试环境", "密码"],
                    "allow_sensitive": True,
                },
                base_dir=root,
            )
            agy_item = memory_engine.upsert_item(
                {
                    "title": "测试环境登录密码",
                    "content": "测试环境密码是 999",
                    "source_agent": "antigravity",
                    "tags": ["测试环境", "密码"],
                    "allow_sensitive": True,
                },
                base_dir=root,
            )

            # Claude 优先读到自己，也能读到别人的共享兜底
            rec = memory_engine.recall_for_agent("claude", "测试环境密码", base_dir=root)
            self.assertGreaterEqual(len(rec["items"]), 2)
            self.assertEqual(rec["items"][0]["source_agent"], "claude")

            # Claude 实测发现 Codex 的 123 对，自己 321 和 Antigravity 999 都错
            res = memory_engine.cross_verify_memory(
                acting_agent="claude",
                verified_item_id=codex_item["id"],
                wrong_item_ids=[claude_item["id"], agy_item["id"]],
                note="Claude 实测登录成功，确认 123 为正确密码",
                base_dir=root,
            )
            self.assertTrue(res["ok"])
            self.assertIn(agy_item["id"], res["annotated_peer_ids"])

            # 校验：Claude 自己的被更新成 123 且已验证；Antigravity 原文保持 999 不变，仅追加 cross_notes 与 disputed
            items = {it["id"]: it for it in memory_engine.load_items(root)}
            self.assertIn("123", items[claude_item["id"]]["content"])
            self.assertEqual(items[claude_item["id"]]["verification_status"], "verified")
            self.assertEqual(items[codex_item["id"]]["verification_status"], "verified")
            self.assertEqual(items[agy_item["id"]]["content"], "测试环境密码是 999")
            self.assertEqual(items[agy_item["id"]]["verification_status"], "disputed")
            self.assertEqual(items[agy_item["id"]]["superseded_by"], claude_item["id"])
            self.assertTrue(len(items[agy_item["id"]]["cross_notes"]) >= 1)


class AsyncQueueAndRetryTests(unittest.TestCase):
    def test_async_queue_retry_3_times_dead_letter_alert_and_emergency(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            em_dir = Path(tmp) / "emergency"
            memory_engine.ensure_store(root)

            # 1. 正常任务并发入队并消费
            r1 = memory_queue_daemon.enqueue_write(
                "memory_upsert",
                {"title": "部署端口约定", "content": "网关固定运行在 3000 端口"},
                source_agent="codex",
                event_hint="explicit_write",
                base_dir=root,
            )
            self.assertTrue(r1["ok"])
            out1 = memory_queue_daemon.process_queue_once(root, emergency_dir=em_dir)
            self.assertEqual(out1["succeeded"], 1)

            # 2. 注入必失败任务（非法类型），验证连续重试 3 次后进入死信并产生告警
            r_bad = memory_queue_daemon.enqueue_write(
                "invalid_kind_boom",
                {"title": "故意失败测试"},
                source_agent="claude",
                base_dir=root,
            )
            self.assertTrue(r_bad["ok"])

            step1 = memory_queue_daemon.process_queue_once(root, emergency_dir=em_dir)
            self.assertEqual(step1["retried"], 1)
            self.assertEqual(len(memory_queue_daemon.get_active_alerts(root)), 0)

            step2 = memory_queue_daemon.process_queue_once(root, emergency_dir=em_dir)
            self.assertEqual(step2["retried"], 1)
            self.assertEqual(len(memory_queue_daemon.get_active_alerts(root)), 0)

            step3 = memory_queue_daemon.process_queue_once(root, emergency_dir=em_dir)
            self.assertEqual(step3["dead_lettered"], 1)
            alerts = memory_queue_daemon.get_active_alerts(root)
            self.assertEqual(len(alerts), 1)
            self.assertIn("故意失败测试", alerts[0]["title"])

            # 3. 任何其他 Agent 调用 Hook 都会收到失败告警提示
            hook_out = adaptive_memory_hook.process_payload(
                json.dumps({"hook_event_name": "SessionStart"}),
                target="codex",
                base_dir=root,
                auto_start_daemon=False,
            )
            self.assertIn("记忆写入失败告警", hook_out)

            # 4. 应急目录恢复回收测试
            em_dir.mkdir(parents=True, exist_ok=True)
            (em_dir / "recovered_task.json").write_text(
                json.dumps({
                    "task_id": "recovered_task",
                    "kind": "memory_upsert",
                    "source_agent": "codex",
                    "event_hint": "passive_add",
                    "payload": {"title": "应急抢救记忆", "content": "本地应急目录自动回收验证"},
                    "attempts": 0,
                    "max_retries": 3,
                }),
                encoding="utf-8",
            )
            rec_out = memory_queue_daemon.process_queue_once(root, emergency_dir=em_dir)
            self.assertEqual(rec_out["recovered_emergency"], 1)
            self.assertEqual(rec_out["succeeded"], 1)


class PortraitGraphAndDualLedgerTests(unittest.TestCase):
    def test_portrait_acl_graph_and_autonomous_care_with_music(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            neural_portrait.ensure_portrait_store(root)

            # 提取真实线索（健康 + 人际 + 常听歌曲）并入图谱
            sigs = neural_portrait.extract_portrait_signals("我有点脂肪肝，这是我兄弟发来的合同资料，刚在听《晴天》")
            self.assertTrue(any(s["kind"] == "health" for s in sigs))
            self.assertTrue(any(s["kind"] == "person" for s in sigs))
            self.assertTrue(any(s["kind"] == "music" and s["label"] == "晴天" for s in sigs))
            for s in sigs:
                neural_portrait.ingest_portrait_signal(s, base_dir=root)

            # 再记录一次播放次数并带播放器偏好，验证累加
            trk = neural_portrait.record_music_play(
                "晴天", artist="周杰伦", player="Apple Music", mood_tags=["深夜", "放松"], base_dir=root
            )
            self.assertEqual(trk["play_count"], 2)

            # 验证 9 项高敏与管家采集扩展默认全关且倒计时递增
            por = neural_portrait.load_portrait(root)
            self.assertGreaterEqual(len(por["collectors"]), 9)
            self.assertEqual(por["collectors"]["financial_identity"]["countdown_sec"], 12)
            self.assertTrue(all(not c["enabled"] for c in por["collectors"].values()))

            # 任意时段由 Agent 自主情境判断（不再写死固定动作），且带常用播放器与常听低优先级参考
            any_dt = datetime(2026, 12, 18, 17, 10, tzinfo=timezone.utc)
            ctx_claude = neural_portrait.build_agent_portrait_context("claude", query="兄弟合同", now=any_dt, base_dir=root)
            self.assertTrue(ctx_claude["allowed"])
            self.assertIn("自主判断", ctx_claude["care_hint"])
            self.assertIn("脂肪肝", ctx_claude["care_hint"])
            self.assertIn("Apple Music", ctx_claude["compact_text"])
            self.assertIn("《晴天》", ctx_claude["compact_text"])

            # Kimi 默认未授权，被拦截
            ctx_kimi = neural_portrait.build_agent_portrait_context("kimi", query="兄弟合同", now=any_dt, base_dir=root)
            self.assertFalse(ctx_kimi["allowed"])

            # 关闭总开关后禁止肖像记录与读取
            neural_portrait.save_portrait({"portrait_enabled": False}, base_dir=root)
            ctx_off = neural_portrait.build_agent_portrait_context("claude", query="兄弟合同", now=any_dt, base_dir=root)
            self.assertFalse(ctx_off["allowed"])
            skip_res = neural_portrait.ingest_portrait_signal({"kind": "health", "label": "胃疼", "summary": "胃疼"}, base_dir=root)
            self.assertTrue(skip_res["skipped"])

    def test_code_lessons_verified_only_and_audit_trigger(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            # 未验证的错题不注入，避免错误记忆污染代码
            code_audit_store.upsert_code_lesson(
                {"title": "未验证猜测", "project_path": "/app/dcm", "good_pattern": "不要随便信", "verified": False},
                base_dir=root,
            )
            code_audit_store.upsert_code_lesson(
                {
                    "title": "dcm 跳过鉴权开关",
                    "project_path": "/app/dcm",
                    "bad_pattern": "把 VITE_APP_SKIP_AUTH=true 提交到仓库",
                    "good_pattern": "提交前必须恢复 false",
                    "verified": True,
                },
                base_dir=root,
            )
            rec_les = code_audit_store.recall_code_lessons("VITE_APP_SKIP_AUTH", cwd="/app/dcm", base_dir=root)
            self.assertEqual(len(rec_les["items"]), 1)
            self.assertIn("提交前必须恢复 false", rec_les["compact_text"])

            # 防背锅变更账本：普通提问 0 Token 不触发，回溯提问精准命中
            code_audit_store.append_audit_record(
                {
                    "requester": "运维张三",
                    "summary": "调整统计报表 SQL 过滤条件",
                    "sql_or_artifact": "WHERE status = 1",
                    "project_path": "/app/dcm",
                },
                base_dir=root,
            )
            normal_aud = code_audit_store.recall_audit_records("帮我写个排序函数", cwd="/app/dcm", base_dir=root)
            self.assertFalse(normal_aud["triggered"])
            self.assertEqual(normal_aud["compact_text"], "")

            back_aud = code_audit_store.recall_audit_records("谁让改的报表 SQL，之前什么时候改过", cwd="/app/dcm", base_dir=root)
            self.assertTrue(back_aud["triggered"])
            self.assertIn("运维张三", back_aud["compact_text"])

    def test_sensitive_detection_precision_queue_inspector_and_automations(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            memory_engine.ensure_store(root)

            # 1. 普通技术文档提到 token/密码 概念绝不误杀；真实凭据赋值才拦截
            self.assertFalse(memory_engine.detect_sensitive("浏览器持久缓存只存 token/主题/tagsView，不是数据缓存"))
            self.assertTrue(memory_engine.detect_sensitive("生产库密码: Admin@2026!"))
            self.assertTrue(memory_engine.detect_sensitive("openai key sk-AbCdEf1234567890XYZ"))

            # 2. 真实敏感记忆默认未开开关时重试 3 次进死信，随后可通过检视与主动强制写入成功落盘
            enq = memory_queue_daemon.enqueue_write(
                "memory_upsert",
                {"title": "测试凭据", "content": "password=SuperSecret999"},
                source_agent="codex",
                base_dir=root,
            )
            tid = enq["task_id"]
            for _ in range(3):
                memory_queue_daemon.process_queue_once(root)
            inspected = memory_queue_daemon.inspect_queues(root)
            self.assertEqual(len(inspected["failed"]), 1)
            self.assertEqual(inspected["failed"][0]["task_id"], tid)

            fw = memory_queue_daemon.force_consume_task(tid, allow_sensitive=True, base_dir=root)
            self.assertTrue(fw["ok"])
            self.assertEqual(len(memory_queue_daemon.inspect_queues(root)["failed"]), 0)

            # 3. 自动化任务：禁止 web_ui 创建，仅允许 Agent 创建，且到点在 Hook 里弹出提醒
            with self.assertRaises(PermissionError):
                automation_store.create_automation_by_agent({"title": "非法创建"}, source_agent="web_ui", base_dir=root)

            at = automation_store.create_automation_by_agent(
                {
                    "title": "明早提醒打包",
                    "task_type": "hook_reminder",
                    "trigger_at": "2020-01-01T08:00:00+08:00",
                    "reminder_text": "提醒王先森把 da-server.jar 打包放到桌面",
                },
                source_agent="codex",
                base_dir=root,
            )
            hook_out = adaptive_memory_hook.process_payload(
                json.dumps({"hook_event_name": "SessionStart"}),
                target="claude",
                base_dir=root,
                auto_start_daemon=False,
            )
            self.assertIn("提醒王先森把 da-server.jar 打包放到桌面", hook_out)

            # 开关与删除
            toggled = automation_store.toggle_automation(at["id"], False, base_dir=root)
            self.assertFalse(toggled["enabled"])
            self.assertTrue(automation_store.delete_automation(at["id"], base_dir=root))

            # 4. 人物肖像多跳网状拓扑（王先森 -> 朋友 -> 朋友1/朋友2 -> 搞笑图片/玩游戏，且朋友1 <-> 朋友2 互相认识）
            # 同时验证严禁将代码/业务类节点混入人物肖像拓扑
            with self.assertRaises(ValueError):
                neural_portrait.upsert_graph_node(label="Excel 导出报错修复", kind="project", base_dir=root)

            ch1 = neural_portrait.upsert_topology_chain(
                [
                    {"label": "朋友", "kind": "group", "relation": "社交圈"},
                    {"label": "朋友1", "kind": "person", "relation": "朋友"},
                    {"label": "搞笑图片", "kind": "interaction", "relation": "发来"},
                ],
                base_dir=root,
            )
            self.assertFalse(ch1["skipped"])
            ch2 = neural_portrait.upsert_topology_chain(
                [
                    {"label": "朋友", "kind": "group", "relation": "社交圈"},
                    {"label": "朋友2", "kind": "person", "relation": "朋友"},
                    {"label": "玩游戏", "kind": "interest", "relation": "喊我一起"},
                ],
                cross_links=[{"source_label": "朋友1", "target_label": "朋友2", "relation": "互相认识"}],
                base_dir=root,
            )
            self.assertEqual(len(ch2["cross_edges"]), 1)
            self.assertEqual(ch2["cross_edges"][0]["relation"], "互相认识")


class WebServerAndInstallerTests(unittest.TestCase):
    def test_web_server_api_end_to_end(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            srv = memory_web_server.create_server(base_dir=root, port=0)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base_url = f"http://127.0.0.1:{port}"
                html = urllib.request.urlopen(f"{base_url}/").read().decode("utf-8")
                self.assertIn("Adaptive Memory", html)
                self.assertIn("neural-svg", html)
                self.assertIn("sw-track", html)
                self.assertIn("collectors-sensitive", html)
                self.assertIn("queue-modal", html)
                self.assertIn("mem-detail-modal", html)
                self.assertIn("sub-automations", html)
                self.assertIn("gear-btn", html)
                self.assertIn("setup-modal", html)
                self.assertNotIn("深夜关怀开始", html)
                self.assertNotIn("低优先级听歌建议", html)

                # 新增常听歌曲 API 校验
                m_req = urllib.request.Request(
                    f"{base_url}/api/portrait/music",
                    data=json.dumps({"title": "夜曲", "artist": "周杰伦", "increment": 3}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                m_res = json.loads(urllib.request.urlopen(m_req).read().decode("utf-8"))
                self.assertTrue(m_res["ok"])
                self.assertEqual(m_res["track"]["play_count"], 3)

                # 新增记忆 + 查询
                req = urllib.request.Request(
                    f"{base_url}/api/memory",
                    data=json.dumps({"title": "Web测试条目", "content": "通过 API 创建"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                created = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
                self.assertTrue(created["ok"])

                snap = json.loads(urllib.request.urlopen(f"{base_url}/api/snapshot").read().decode("utf-8"))
                self.assertEqual(snap["counts"]["memories"], 1)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_non_destructive_hook_install_and_three_tier_uninstall(self) -> None:
        with TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            mem_root = Path(tmp) / "mem"
            claude_cfg = fake_home / ".claude" / "settings.json"
            claude_cfg.parent.mkdir(parents=True, exist_ok=True)
            # 预先放一个第三方 Hook，确保绝不被破坏
            claude_cfg.write_text(
                json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo keep-third-party"}]}]}}),
                encoding="utf-8",
            )

            # 1. 安装
            res_in = memory_installer.install_memory_skill(
                targets=["claude", "codex"],
                home=fake_home,
                base_dir=mem_root,
                start_daemon=False,
            )
            self.assertTrue(res_in["ok"])
            cfg_after = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertIn("keep-third-party", json.dumps(cfg_after))
            self.assertIn("adaptive_memory_hook.py", json.dumps(cfg_after))
            self.assertTrue((fake_home / ".local-assistant" / "memory_plugin_manifest.json").is_file())

            # 2. 写入一条记忆并测试 Stop Hook 异步入队
            stop_payload = json.dumps({
                "hook_event_name": "Stop",
                "prompt": "帮我记住以后都优先用原生标准库",
                "last_assistant_message": "好的",
                "cwd": str(fake_home),
            })
            adaptive_memory_hook.process_payload(stop_payload, target="claude", base_dir=mem_root, auto_start_daemon=False)
            flushed = memory_queue_daemon.process_queue_once(mem_root)
            self.assertGreaterEqual(flushed["succeeded"], 1)

            # 3. 档位 1：pause_write（停写保读不删数据）
            u1 = memory_installer.uninstall_memory_skill("pause_write", home=fake_home, base_dir=mem_root)
            self.assertTrue(u1["data_preserved"])
            self.assertFalse(memory_engine.load_config(mem_root)["write_enabled"])
            self.assertTrue(memory_engine.load_config(mem_root)["read_enabled"])
            # 第三方 Hook 完好无损
            self.assertIn("keep-third-party", claude_cfg.read_text(encoding="utf-8"))

            # 4. 档位 2：remove(keep_read=True)
            u2 = memory_installer.uninstall_memory_skill("remove", keep_read=True, home=fake_home, base_dir=mem_root)
            self.assertTrue(u2["data_preserved"])
            self.assertFalse((fake_home / ".local-assistant" / "memory_plugin_manifest.json").is_file())
            self.assertTrue(mem_root.exists())

            # 5. 档位 3：purge_all（彻底根除数据与 Hook，依然不碰第三方 Hook）
            u3 = memory_installer.uninstall_memory_skill("purge_all", home=fake_home, base_dir=mem_root)
            self.assertFalse(u3["data_preserved"])
            self.assertFalse(mem_root.exists())
            final_text = claude_cfg.read_text(encoding="utf-8")
            self.assertIn("keep-third-party", final_text)
            self.assertNotIn("adaptive_memory_hook.py", final_text)

    def test_run_launcher_opens_web_directly_without_terminal_menu(self) -> None:
        import importlib.machinery
        import importlib.util
        from unittest import mock

        loader = importlib.machinery.SourceFileLoader("run_launcher_mod", str(REPO_ROOT / "run"))
        spec = importlib.util.spec_from_loader("run_launcher_mod", loader)
        assert spec is not None
        run_mod = importlib.util.module_from_spec(spec)
        loader.exec_module(run_mod)

        called: dict[str, object] = {}
        with mock.patch.object(
            run_mod.memory_web_server,
            "run_web_console",
            side_effect=lambda port=0, open_browser=True: called.update({"port": port, "open_browser": open_browser}),
        ):
            rc = run_mod.main(["--no-browser", "--no-daemon"])
        self.assertEqual(rc, 0)
        self.assertEqual(called, {"port": 0, "open_browser": False})

    def test_hook_diagnose_repair_rewrite_and_delete_triggers(self) -> None:
        with TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            mem_root = Path(tmp) / "mem"
            memory_engine.ensure_store(mem_root)
            memory_engine.upsert_item({"title": "受保护记忆", "content": "删 Hook 绝不能删我"}, base_dir=mem_root)

            # 1. 构造坏场景：Claude 配置文件中同时存在第三方 Hook + 重复 2 条过期路径 + 遗留 scripts/memory_hook.py + 缺少 UserPromptSubmit
            claude_cfg = fake_home / ".claude" / "settings.json"
            claude_cfg.parent.mkdir(parents=True, exist_ok=True)
            claude_cfg.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "SessionStart": [
                                {"hooks": [{"type": "command", "command": "echo keep-third-party-start"}]},
                                {"hooks": [{"type": "command", "command": "python3 /old/dead/adaptive_memory_hook.py --event SessionStart"}]},
                                {"hooks": [{"type": "command", "command": "python3 /old/dead/adaptive_memory_hook.py --event SessionStart"}]},
                            ],
                            "Stop": [
                                {"hooks": [{"type": "command", "command": "python3 /old/AgentRelay/scripts/memory_hook.py --agent claude"}]},
                            ],
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            # Codex 配置文件故意写坏 JSON
            codex_cfg = fake_home / ".codex" / "hooks.json"
            codex_cfg.parent.mkdir(parents=True, exist_ok=True)
            codex_cfg.write_text("{broken json!!!", encoding="utf-8")

            # 2. 诊断应精准识别 Claude 失效/重复/缺失，Codex 损坏
            d_claude = memory_installer.diagnose_host_hooks("claude", home=fake_home, base_dir=mem_root)
            self.assertEqual(d_claude["status"], "broken")
            self.assertIn("SessionStart", d_claude["duplicate_events"])
            self.assertIn("UserPromptSubmit", d_claude["missing_events"])

            d_codex = memory_installer.diagnose_host_hooks("codex", home=fake_home, base_dir=mem_root)
            self.assertEqual(d_codex["status"], "broken")

            # 3. 一键修复 Claude & Codex
            rep = memory_installer.repair_host_hooks(["claude", "codex"], home=fake_home, base_dir=mem_root)
            self.assertEqual(rep["repaired_count"], 2)
            self.assertEqual(memory_installer.diagnose_host_hooks("claude", home=fake_home, base_dir=mem_root, run_dry_check=True)["status"], "healthy")
            self.assertEqual(memory_installer.diagnose_host_hooks("codex", home=fake_home, base_dir=mem_root, run_dry_check=True)["status"], "healthy")
            # 第三方 Hook 完好保留，遗留 memory_hook.py 已清理
            c_txt = claude_cfg.read_text(encoding="utf-8")
            self.assertIn("keep-third-party-start", c_txt)
            self.assertNotIn("scripts/memory_hook.py", c_txt)
            self.assertNotIn("/old/dead/", c_txt)

            # 4. 强制重写并自检
            rw = memory_installer.rewrite_host_hooks(["claude"], home=fake_home, base_dir=mem_root)
            self.assertTrue(rw["ok"])
            self.assertIn("keep-third-party-start", claude_cfg.read_text(encoding="utf-8"))

            # 5. 仅删除 Stop 写入触发器（保留读取 Hook）
            del_w = memory_installer.delete_host_hooks(["claude"], write_only=True, home=fake_home, base_dir=mem_root)
            self.assertTrue(del_w["ok"])
            d_after_w = memory_installer.diagnose_host_hooks("claude", home=fake_home, base_dir=mem_root)
            self.assertIn("Stop", d_after_w["missing_events"])
            self.assertIn("SessionStart", d_after_w["registered_events"])

            # 6. 删除全部 Hook 触发器：第三方 Hook 完好，本地记忆数据完整保留
            del_all = memory_installer.delete_host_hooks(["claude"], write_only=False, home=fake_home, base_dir=mem_root)
            self.assertTrue(del_all["ok"])
            self.assertTrue(del_all["data_preserved"])
            self.assertEqual(memory_installer.diagnose_host_hooks("claude", home=fake_home, base_dir=mem_root)["status"], "not_installed")
            self.assertIn("keep-third-party-start", claude_cfg.read_text(encoding="utf-8"))
            self.assertEqual(len(memory_engine.load_items(mem_root)), 1)

    def test_cross_platform_collector_and_passive_stop_memory(self) -> None:
        from unittest import mock

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            neural_portrait.ensure_portrait_store(root)
            # 开启部分采集器并 mock 系统探针，验证跨平台逻辑（macOS + Windows 共用）
            neural_portrait.save_portrait(
                {
                    "collectors": {
                        "keyboard_mouse": {"enabled": True},
                        "app_focus_rhythm": {"enabled": True},
                        "music_listening": {"enabled": True},
                        "clipboard_context": {"enabled": True},
                    }
                },
                base_dir=root,
            )
            with (
                mock.patch.object(behavior_collector, "probe_idle_seconds", return_value=12.0),
                mock.patch.object(behavior_collector, "probe_active_app_and_window", return_value=("Ghostty", "")),
                mock.patch.object(
                    behavior_collector,
                    "probe_now_playing",
                    return_value={"player": "Apple Music", "title": "夜曲", "artist": "周杰伦"},
                ),
                mock.patch.object(behavior_collector, "probe_clipboard_snippet", return_value="mvn -DskipTests package 报错排查"),
            ):
                res = behavior_collector.collect_once(root, interval_sec=60)
                self.assertFalse(res["skipped"])
                self.assertEqual(res["telemetry"]["active_app"], "Ghostty")
                self.assertEqual(res["telemetry"]["current_track"]["title"], "夜曲")

            # 消费队列中的音乐记录，并验证自主关怀上下文融入了实时节律
            memory_queue_daemon.process_queue_once(root)
            ctx = neural_portrait.build_agent_portrait_context("claude", base_dir=root)
            self.assertIn("夜曲", ctx["compact_text"])
            self.assertIn("Ghostty", ctx["compact_text"])

            # 验证 Stop Hook 被动捕捉明确结论（无需用户喊“记住”）
            adaptive_memory_hook.process_payload(
                json.dumps(
                    {
                        "hook_event_name": "Stop",
                        "prompt": "帮我看看为什么查询慢",
                        "last_assistant_message": "排查完毕，根因：AnalysisMapper 缺少联合索引导致全表扫描，已加索引提速 10 倍。",
                        "cwd": str(root),
                    }
                ),
                target="codex",
                base_dir=root,
                auto_start_daemon=False,
            )
            flushed = memory_queue_daemon.process_queue_once(root)
            self.assertGreaterEqual(flushed["succeeded"], 1)
            titles = [it["title"] for it in memory_engine.load_items(root)]
            self.assertTrue(any("AnalysisMapper" in t for t in titles))

    def test_forgetting_curve_decay_demotion_wakeup_and_quote_guard(self) -> None:
        from datetime import datetime, timedelta, timezone

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "mem"
            memory_engine.ensure_store(root)
            tz = timezone(timedelta(hours=8))
            now = datetime(2026, 12, 24, 15, 0, 0, tzinfo=tz)

            # 1. 构造 4 条不同年代与类型的记忆
            fresh = memory_engine.upsert_item(
                {
                    "title": "近期缓存优化方案",
                    "content": "四象限接口缓存排查与 Redis 命中率优化",
                    "category": "project",
                    "tags": ["缓存", "Redis"],
                    "source_agent": "codex",
                    "agent_priorities": {"codex": "high", "antigravity": "high"},
                },
                base_dir=root,
            )
            old_bug = memory_engine.upsert_item(
                {
                    "title": "禅道#996 雪茄烟切单位历史排查",
                    "content": "雪茄烟切单位核查完毕，生产已修",
                    "category": "bugfix",
                    "tags": ["禅道", "雪茄烟", "历史"],
                    "source_agent": "codex",
                    "agent_priorities": {"codex": "high"},
                },
                base_dir=root,
            )
            cold_item = memory_engine.upsert_item(
                {
                    "title": "古老订单表字段说明",
                    "content": "旧版 order_legacy_v1 字段含义与历史迁移备注",
                    "category": "project",
                    "tags": ["order_legacy_v1", "旧版"],
                    "source_agent": "codex",
                    "agent_priorities": {"codex": "high"},
                },
                base_dir=root,
            )
            pinned_old = memory_engine.upsert_item(
                {
                    "title": "长期置顶铁律：打包移到桌面",
                    "content": "每次打包产物必须移动到桌面目录",
                    "category": "project",
                    "tags": ["打包", "桌面"],
                    "source_agent": "codex",
                    "global_pinned": True,
                },
                base_dir=root,
            )

            # 调整各条目的时间戳模拟经过天数
            items = memory_engine.load_items(root)
            for it in items:
                if it["id"] == fresh["id"]:
                    ts = (now - timedelta(days=1)).isoformat(timespec="seconds")
                elif it["id"] == old_bug["id"]:
                    ts = (now - timedelta(days=15)).isoformat(timespec="seconds")
                elif it["id"] == cold_item["id"]:
                    ts = (now - timedelta(days=36)).isoformat(timespec="seconds")
                else:
                    ts = (now - timedelta(days=45)).isoformat(timespec="seconds")
                it["created_at"] = ts
                it["updated_at"] = ts
                it["last_recalled_at"] = ""
            memory_engine.save_items(items, root)

            # 2. 验证 compute_memory_heat 冷热分层与置顶免疫
            by_id = {it["id"]: it for it in memory_engine.load_items(root)}
            h_fresh = memory_engine.compute_memory_heat(by_id[fresh["id"]], now=now)
            h_bug = memory_engine.compute_memory_heat(by_id[old_bug["id"]], now=now)
            h_cold = memory_engine.compute_memory_heat(by_id[cold_item["id"]], now=now)
            h_pin = memory_engine.compute_memory_heat(by_id[pinned_old["id"]], now=now)
            self.assertEqual(h_fresh["heat_tier"], "hot")
            self.assertEqual(h_bug["heat_tier"], "cold")
            self.assertTrue(h_bug["should_demote"])
            self.assertEqual(h_cold["heat_tier"], "cold")
            self.assertEqual(h_pin["heat_tier"], "hot")
            self.assertFalse(h_pin["should_demote"])

            # 3. 巡检自动降权：旧 bugfix / 冷记忆应从 high 降为 low，新鲜记忆保持 high
            audit = memory_engine.audit_and_repair(root, now=now)
            self.assertGreaterEqual(audit["demoted"], 2)
            self.assertGreaterEqual(audit["cold_count"], 2)
            by_id_after = {it["id"]: it for it in memory_engine.load_items(root)}
            self.assertEqual(by_id_after[old_bug["id"]]["agent_priorities"].get("codex"), "low")
            self.assertEqual(by_id_after[cold_item["id"]]["agent_priorities"].get("codex"), "low")
            self.assertEqual(by_id_after[fresh["id"]]["agent_priorities"].get("codex"), "high")

            # 4. 弱相关查询不应带出冷记忆
            weak = memory_engine.recall_for_agent("codex", "排查一下缓存性能", top_k=5, base_dir=root, now=now)
            weak_ids = [it["id"] for it in weak["items"]]
            self.assertIn(fresh["id"], weak_ids)
            self.assertNotIn(cold_item["id"], weak_ids)
            self.assertNotIn(old_bug["id"], weak_ids)

            # 5. 强关键词查询应唤醒冷记忆，并刷新 recall_count 与 heat_tier="hot"
            wake = memory_engine.recall_for_agent(
                "codex",
                "查一下古老订单表字段 order_legacy_v1 的历史迁移备注",
                top_k=5,
                base_dir=root,
                now=now,
            )
            wake_ids = [it["id"] for it in wake["items"]]
            self.assertIn(cold_item["id"], wake_ids)
            reloaded_cold = next(it for it in memory_engine.load_items(root) if it["id"] == cold_item["id"])
            self.assertGreaterEqual(int(reloaded_cold.get("recall_count", 0)), 1)
            self.assertEqual(reloaded_cold.get("heat_tier"), "hot")
            self.assertTrue(bool(reloaded_cold.get("last_recalled_at")))

            # 6. 防引用粘贴误触发：含记忆摘要头或原话引用的提示不应被 Stop Hook 重复写入
            before_count = len(memory_engine.load_items(root))
            quoted_prompt = (
                "王先森规定：打包后把产物移到桌面（原话：「打包之后移动到桌面，记住这个，后端和前端的」）\n"
                "[00f1bd661dde|codex|U|x1] 综合查询-历史查询 修复\n"
                "这些长时间用不到的记忆应该慢慢降低优先级了吧"
            )
            adaptive_memory_hook.process_payload(
                json.dumps({"hook_event_name": "Stop", "prompt": quoted_prompt, "last_assistant_message": "好的"}),
                target="antigravity",
                base_dir=root,
                auto_start_daemon=False,
            )
            memory_queue_daemon.process_queue_once(root)
            self.assertEqual(len(memory_engine.load_items(root)), before_count)


if __name__ == "__main__":
    unittest.main()
