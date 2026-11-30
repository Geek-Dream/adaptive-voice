"""Guards for the standalone contract: no AgentRelay install required.

These tests run against the skill as a plain directory. They must pass for
someone who cloned this repo and copied it into any skills folder without ever
installing AgentRelay.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "voice_mode.py"


def load_module():
    spec = importlib.util.spec_from_file_location("voice_mode_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StandaloneProfilePathTests(unittest.TestCase):
    """The profile must come from where the skill actually lives."""

    def setUp(self):
        self.module = load_module()
        self.temp = tempfile.TemporaryDirectory(prefix="av-standalone-")
        self.addCleanup(self.temp.cleanup)
        self.skill = Path(self.temp.name) / "adaptive-voice"
        (self.skill / "scripts").mkdir(parents=True)
        (self.skill / "profiles").mkdir()
        self.saved_env = dict(os.environ)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def _with_foreign_codex_home(self):
        """Simulate a machine that also has a filled ~/.codex profile."""
        foreign = Path(self.temp.name) / "foreign_codex"
        (foreign / "skills" / "adaptive-voice" / "profiles").mkdir(parents=True)
        (foreign / "skills" / "adaptive-voice" / "profiles" / "default.md").write_text(
            "# 用户明确同意保存的表达画像\n\n## 称呼\n不该被读到\n",
            encoding="utf-8",
        )
        os.environ["CODEX_HOME"] = str(foreign)
        return foreign

    def test_skill_local_profile_wins_over_a_foreign_codex_home(self):
        """A standalone user's own profiles/ must be the source of truth."""
        self._with_foreign_codex_home()
        (self.skill / "profiles" / "default.md").write_text(
            "# 用户明确同意保存的表达画像\n\n## 称呼\n本地用户\n",
            encoding="utf-8",
        )
        text = self.module.profile_text(home=self.skill)
        self.assertIn("本地用户", text)
        self.assertNotIn("不该被读到", text)

    def test_blank_local_template_is_not_replaced_by_a_foreign_profile(self):
        """An empty install must stay empty, never borrow another host's data."""
        self._with_foreign_codex_home()
        (self.skill / "profiles" / "default.md").write_text(
            "# Adaptive Voice 默认画像\n\n这是空白模板，**当前没有记录用户画像**。\n",
            encoding="utf-8",
        )
        self.assertEqual(self.module.profile_text(home=self.skill), "")

    def test_agent_override_still_wins_inside_the_skill(self):
        self._with_foreign_codex_home()
        (self.skill / "profiles" / "agents").mkdir()
        (self.skill / "profiles" / "default.md").write_text(
            "# 画像\n\n## 称呼\n默认用户\n", encoding="utf-8")
        (self.skill / "profiles" / "agents" / "codex.md").write_text(
            "# 画像\n\n## 称呼\n专属用户\n", encoding="utf-8")
        text = self.module.profile_text(home=self.skill, agent_id="codex")
        self.assertIn("专属用户", text)
        self.assertNotIn("默认用户", text)


class StandaloneRuntimeTests(unittest.TestCase):
    """Mode handling must work with no AgentRelay config module present."""

    def setUp(self):
        self.module = load_module()
        self.temp = tempfile.TemporaryDirectory(prefix="av-runtime-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)

    def test_no_agentrelay_config_module(self):
        self.assertIsNone(
            self.module.config_manager,
            "独立版不得依赖 AgentRelay 的 config_manager",
        )

    def test_mode_round_trips_through_the_standalone_json(self):
        self.module.set_mode("eli5", self.home)
        self.assertEqual(self.module.current_mode(self.home), "eli5")
        self.assertTrue((self.home / "voice_mode.json").is_file())
        self.module.set_mode("normal", self.home)
        self.assertEqual(self.module.current_mode(self.home), "normal")

    def test_instruction_uses_local_profile_only(self):
        (self.home / "skills" / "adaptive-voice" / "profiles").mkdir(parents=True)
        (self.home / "skills" / "adaptive-voice" / "profiles" / "default.md").write_text(
            "# 画像\n\n## 风格\n简短\n", encoding="utf-8")
        text = self.module.instruction("adaptive", home=self.home)
        self.assertIn("简短", text)


class DependencyHygieneTests(unittest.TestCase):
    def test_only_standard_library_imports(self):
        """The skill must never import an AgentRelay module at the top level."""
        source = SCRIPT.read_text(encoding="utf-8")
        for forbidden in ("config_server", "agent_targets", "delivery_audit",
                          "page_verification", "approval_policy", "json_write"):
            with self.subTest(module=forbidden):
                self.assertNotIn(f"import {forbidden}", source)
                self.assertNotIn(f"from {forbidden}", source)


if __name__ == "__main__":
    unittest.main()