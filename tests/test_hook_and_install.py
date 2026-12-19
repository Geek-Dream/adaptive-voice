"""Tests for Adaptive Voice standalone hook, installer, and bug fixes."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AdaptiveVoiceBugfixTests(unittest.TestCase):
    def setUp(self):
        self.voice = _load("av_voice_mode_fix", REPO_ROOT / "scripts" / "voice_mode.py")
        self.memory = _load("av_profile_memory_fix", REPO_ROOT / "scripts" / "profile_memory.py")
        self.temp = tempfile.TemporaryDirectory(prefix="av-bugfix-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_secret_candidates_are_blocked(self):
        with self.assertRaises(self.memory.CandidateError):
            self.memory.note(self.root, field="密码", proposed="abc", evidence="我的密码是 123456")
        with self.assertRaises(self.memory.CandidateError):
            self.memory.note(
                self.root,
                field="表达风格",
                proposed="用 token",
                evidence="api_key=sk-1234567890abcdef123456",
            )

    def test_similar_proposals_merge_into_same_candidate(self):
        c1 = self.memory.note(self.root, field="表达风格", proposed="先给结论再说细节", evidence="先给结论")
        c2 = self.memory.note(self.root, field="表达风格", proposed="先给结论再展开细节", evidence="结论放最前面")
        c3 = self.memory.note(self.root, field="表达风格", proposed="先给结论再说细节。", evidence="先说结果再解释")
        self.assertEqual(c1["id"], c2["id"])
        self.assertEqual(c2["id"], c3["id"])
        self.assertEqual(c3["occurrences"], 3)
        ready = self.memory.pending(self.root)
        self.assertEqual(len(ready), 1)

    def test_natural_language_with_non_negating_suffix_still_switches(self):
        self.assertEqual(
            self.voice.parse_command("用大白话讲，不要堆术语"),
            {"action": "set", "mode": "eli5"},
        )
        self.assertEqual(
            self.voice.parse_command("切换到个性化，别太啰嗦"),
            {"action": "set", "mode": "adaptive"},
        )
        self.assertIsNone(self.voice.parse_command("不要用大白话"))
        self.assertIsNone(self.voice.parse_command("别切换风格"))
        self.assertIsNone(self.voice.parse_command("用专业术语写一份接口文档"))

    def test_symlinked_profile_is_preserved_and_undo_restores_previous(self):
        shared = self.root / "shared" / "default.md"
        shared.parent.mkdir(parents=True)
        shared.write_text("# 用户明确同意保存的表达画像\n\n## 称呼\n旧称呼\n", encoding="utf-8")

        skill = self.root / "skill"
        (skill / "profiles").mkdir(parents=True)
        link = skill / "profiles" / "default.md"
        link.symlink_to(shared)

        cand = self.voice.note_candidate("称呼", "新称呼", "以后叫我新称呼", home=skill)
        self.voice.accept_candidate(cand["id"], home=skill)
        self.assertTrue(link.is_symlink(), "写入画像不得切断共享软链接")
        self.assertIn("新称呼", shared.read_text(encoding="utf-8"))

        restored = self.voice.restore_profile(home=skill)
        self.assertTrue(restored["restored"])
        self.assertIn("旧称呼", shared.read_text(encoding="utf-8"))

    def test_top_level_pending_respects_home_and_learn_hint_uses_absolute_script_path(self):
        skill = self.root / "custom-home"
        (skill / "profiles").mkdir(parents=True)
        for ev in ("先给结论", "结论前置", "直接说结果"):
            self.voice.note_candidate("表达风格", "先给结论", ev, home=skill)

        res = subprocess.run(
            [sys.executable, "-X", "utf8", str(REPO_ROOT / "scripts" / "voice_mode.py"),
             "pending", "--home", str(skill), "--json"],
            capture_output=True, encoding="utf-8", timeout=15, check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(len(data["candidates"]), 1)

        hint = self.voice.learn_hint("adaptive", home=skill)
        self.assertIn(str((REPO_ROOT / "scripts" / "voice_mode.py").resolve()), hint)
        self.assertIn("待确认画像候选", hint)


class StandaloneHookAndInstallTests(unittest.TestCase):
    def setUp(self):
        self.hook = _load("av_hook_under_test", REPO_ROOT / "hooks" / "adaptive_voice_hook.py")
        self.installer = _load("av_install_under_test", REPO_ROOT / "install.py")
        self.temp = tempfile.TemporaryDirectory(prefix="av-hook-install-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.saved_env = dict(os.environ)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def test_standalone_hook_works_for_codex_claude_and_antigravity(self):
        os.environ["ADAPTIVE_VOICE_FORCE_HOOK"] = "1"
        shared = self.root / "shared-voice"
        (shared / "profiles").mkdir(parents=True)
        (shared / "profiles" / "default.md").write_text(
            "# 用户明确同意保存的表达画像\n\n## 表达风格\n简短直接\n",
            encoding="utf-8",
        )

        # 1. Codex 切换为 adaptive
        out_set = self.hook.process_payload(
            json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "/adaptive-voice adaptive"}),
            target="codex",
            home=shared,
        )
        parsed = json.loads(out_set)
        self.assertIn("adaptive", parsed["hookSpecificOutput"]["additionalContext"])
        self.assertIn("简短直接", parsed["hookSpecificOutput"]["additionalContext"])

        # 2. Claude 下一轮自动注入同一份共享画像与严格表达约束
        out_claude = self.hook.process_payload(
            json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "帮我看下这个报错"}),
            target="claude",
            home=shared,
        )
        claude_ctx = json.loads(out_claude)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("简短直接", claude_ctx)
        self.assertIn("必须严格遵守", claude_ctx)
        self.assertIn("不废话", claude_ctx)
        self.assertIn("不夸张", claude_ctx)
        self.assertIn("禁止项属于硬约束", claude_ctx)

        # 3. Antigravity SessionStart & PreInvocation(0) 严格按官方 protojson 协议注入，PreInvocation(1) 返回 {}
        out_agy_start = self.hook.process_payload(
            json.dumps({"hookEventName": "SessionStart", "conversationId": "c1"}),
            target="antigravity",
            home=shared,
        )
        agy_start = json.loads(out_agy_start)
        self.assertEqual(set(agy_start.keys()), {"injectSteps"})
        self.assertIn("简短直接", agy_start["injectSteps"][0]["systemMessage"]["systemMessage"])

        out_agy0 = self.hook.process_payload(
            json.dumps({"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": "最近熬夜眼睛干，帮我看代码"}),
            target="antigravity",
            home=shared,
        )
        agy0 = json.loads(out_agy0)
        self.assertEqual(set(agy0.keys()), {"injectSteps", "terminationBehavior"})
        self.assertNotIn("additionalContext", agy0)
        agy0_msg = agy0["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("简短直接", agy0_msg)
        self.assertIn("状态信号提醒", agy0_msg)

        out_agy1 = self.hook.process_payload(
            json.dumps({"hookEventName": "PreInvocation", "invocationNum": 1, "lastUserInput": "检查代码"}),
            target="antigravity",
            home=shared,
        )
        self.assertEqual(json.loads(out_agy1), {})

    def test_installer_preserves_existing_profile_and_skips_when_agentrelay_present(self):
        codex_dir = self.root / "codex"
        skill_dir = codex_dir / "skills" / "adaptive-voice"
        (skill_dir / "profiles").mkdir(parents=True)
        filled = "# 用户明确同意保存的表达画像\n\n## 称呼\n重要用户\n"
        (skill_dir / "profiles" / "default.md").write_text(filled, encoding="utf-8")

        self.installer.install_skill_files(skill_dir, codex_dir / "prompts" / "adaptive-voice.md")
        self.assertEqual((skill_dir / "profiles" / "default.md").read_text(encoding="utf-8"), filled)

        # 未装 AgentRelay 时正常注册且去重（同时挂载 SessionStart + UserPromptSubmit）
        cfg = codex_dir / "hooks.json"
        hook_script = skill_dir / "hooks" / "adaptive_voice_hook.py"
        r1 = self.installer.register_hook("codex", cfg, hook_script)
        r2 = self.installer.register_hook("codex", cfg, hook_script)
        self.assertTrue(r1["registered"] and r2["registered"])
        cfg_json = json.loads(cfg.read_text(encoding="utf-8"))
        self.assertEqual(len(cfg_json["hooks"]["SessionStart"]), 1)
        self.assertEqual(len(cfg_json["hooks"]["UserPromptSubmit"]), 1)

        ok, detail = self.installer.verify_hook("codex", hook_script)
        self.assertTrue(ok, detail)

        # Antigravity 注册官方 hooks.json 格式并校验 protojson 干跑
        agy_cfg = self.root / "antigravity" / "hooks.json"
        r_agy = self.installer.register_hook("antigravity", agy_cfg, hook_script)
        self.assertTrue(r_agy["registered"])
        agy_json = json.loads(agy_cfg.read_text(encoding="utf-8"))
        av_block = agy_json["adaptive-voice"]
        self.assertIn("SessionStart", av_block)
        self.assertIn("PreInvocation", av_block)
        self.assertNotIn("events", av_block)
        self.assertNotIn("timeoutMs", av_block)
        self.assertEqual(av_block["PreInvocation"][0]["timeout"], 10)
        ok_agy, detail_agy = self.installer.verify_hook("antigravity", hook_script)
        self.assertTrue(ok_agy, detail_agy)

        # Windows 命令生成安全无括号分支
        win_cmd = self.installer._format_hook_command(
            r"C:\Program Files (x86)\Python312\python.exe",
            Path(r"C:\Users\demo\skills\adaptive-voice\hooks\adaptive_voice_hook.py"),
            "antigravity",
            event="PreInvocation",
            platform_name="nt",
        )
        self.assertIn("-X utf8", win_cmd)
        self.assertNotIn("(echo", win_cmd)

        # 检测到 AgentRelay Hook 时自动跳过避免冲突
        claude_cfg = self.root / "claude" / "settings.json"
        claude_cfg.parent.mkdir(parents=True)
        claude_cfg.write_text(
            json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python agentrelay_hook_shim.py"}]}]}}),
            encoding="utf-8",
        )
        r_skip = self.installer.register_hook("claude", claude_cfg, hook_script)
        self.assertTrue(r_skip["skipped"])

    def test_layered_profile_inheritance_and_live_state_ttl(self):
        voice = _load("av_voice_layered", REPO_ROOT / "scripts" / "voice_mode.py")
        memory = _load("av_mem_layered", REPO_ROOT / "scripts" / "profile_memory.py")
        shared = self.root / "layered-home"
        (shared / "profiles" / "agents").mkdir(parents=True)
        (shared / "profiles" / "default.md").write_text(
            "# 用户明确同意保存的表达画像\n\n- language: zh\n- tone: direct\n\n## 称呼\n默认名\n\n## 禁止项\n禁止生活化比喻\n",
            encoding="utf-8",
        )
        (shared / "profiles" / "agents" / "codex.md").write_text(
            "# 专属画像\n\n## 称呼\n专属名\n",
            encoding="utf-8",
        )
        merged = voice.profile_text(home=shared, agent_id="codex")
        self.assertIn("专属名", merged)
        self.assertNotIn("默认名", merged)
        self.assertIn("禁止生活化比喻", merged)
        self.assertIn("- language: zh", merged)

        # Live state: overwrite + TTL expiration + secret guard + timeline
        from datetime import datetime, timedelta, timezone
        memory.set_state(shared / "profiles", "health", "眼睛有点干", ttl_days=2)
        memory.set_state(shared / "profiles", "health", "已好转", ttl_days=2)
        states = memory.active_states(shared / "profiles")
        self.assertEqual(len(states), 1)
        self.assertEqual(states[0]["value"], "已好转")

        # Instruction includes active live state
        inst = voice.instruction("adaptive", home=shared, agent_id="codex")
        self.assertIn("当前实时状态", inst)
        self.assertIn("已好转", inst)

        # Expired state is filtered out automatically
        future = datetime.now(timezone.utc).astimezone() + timedelta(days=5)
        self.assertEqual(memory.active_states(shared / "profiles", now=future), [])
        self.assertEqual(memory.format_live_state_block(shared / "profiles", now=future), "")

        # Timeline recorded both updates
        tl = memory.recent_timeline(shared / "profiles")
        self.assertGreaterEqual(len(tl), 2)

        # Secret rejected in live state
        with self.assertRaises(memory.CandidateError):
            memory.set_state(shared / "profiles", "note", "api_key=sk-1234567890abcdef123456")


if __name__ == "__main__":
    unittest.main()
