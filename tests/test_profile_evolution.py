"""Profile evolution: candidates accumulate, only acceptance writes the profile.

These run against the standalone skill with no AgentRelay installed, which is
the contract the feature has to satisfy first.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
SCRIPT = SCRIPTS / "voice_mode.py"


def load_voice_mode():
    spec = importlib.util.spec_from_file_location("voice_mode_learn", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_profile_memory():
    spec = importlib.util.spec_from_file_location("profile_memory_learn",
                                                 SCRIPTS / "profile_memory.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CandidatePoolTests(unittest.TestCase):
    def setUp(self):
        self.memory = load_profile_memory()
        self.temp = tempfile.TemporaryDirectory(prefix="av-learn-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_evidence_is_required(self):
        """A guess must not become a candidate: no evidence, no entry."""
        with self.assertRaises(self.memory.CandidateError):
            self.memory.note(self.root, field="称呼", proposed="测试用户", evidence="")
        self.assertFalse(self.memory.candidates_path(self.root).exists())

    def test_same_signal_strengthens_one_candidate(self):
        first = self.memory.note(self.root, field="表达风格",
                                 proposed="先给结论", evidence="先说结论")
        second = self.memory.note(self.root, field="表达风格",
                                  proposed="先给结论", evidence="结论放前面")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["occurrences"], 2)
        self.assertIn("结论放前面", second["evidence"])
        self.assertEqual(
            len(self.memory.candidates_path(self.root).read_text(encoding="utf-8")
                .strip().splitlines()),
            1,
            "同一 field+proposed 不得产生重复候选行",
        )

    def test_pending_hides_weak_signals(self):
        self.memory.note(self.root, field="语气", proposed="直接", evidence="别客套")
        self.assertEqual(self.memory.pending(self.root), [])
        self.memory.note(self.root, field="语气", proposed="直接", evidence="不要客套")
        self.memory.note(self.root, field="语气", proposed="直接", evidence="少废话")
        pending = self.memory.pending(self.root)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["occurrences"], 3)

    def test_note_never_writes_a_profile(self):
        self.memory.note(self.root, field="称呼", proposed="测试用户", evidence="我是测试用户")
        self.assertEqual(list(self.root.glob("*.md")), [])

    def test_corrupt_line_does_not_hide_the_rest(self):
        path = self.memory.candidates_path(self.root)
        self.memory.note(self.root, field="称呼", proposed="测试用户", evidence="我是测试用户")
        with path.open("a", encoding="utf-8") as handle:
            handle.write("{not json\n")
        self.memory.note(self.root, field="语气", proposed="直接", evidence="别绕")
        records = [line for line in path.read_text(encoding="utf-8").splitlines() if line]
        self.assertEqual(len(records), 3)
        self.assertTrue(self.memory.find(self.root, records[0] and json.loads(records[0])["id"]))

    def test_unknown_source_kind_is_refused(self):
        with self.assertRaises(self.memory.CandidateError):
            self.memory.note(self.root, field="称呼", proposed="测试用户",
                             evidence="我是测试用户", source="vibes")

    def test_reject_is_archived_not_lost(self):
        record = self.memory.note(self.root, field="称呼", proposed="测试用户",
                                  evidence="我是测试用户")
        self.memory.reject(self.root, record["id"], reason="用户说不要记")
        self.assertEqual(self.memory.pending(self.root), [])
        archive = self.memory.archive_path(self.root)
        archived = json.loads(archive.read_text(encoding="utf-8").strip().splitlines()[0])
        self.assertEqual(archived["status"], "rejected")
        self.assertEqual(archived["reject_reason"], "用户说不要记")

    def test_accepting_twice_is_refused(self):
        record = self.memory.note(self.root, field="称呼", proposed="测试用户",
                                  evidence="我是测试用户")
        self.memory.accept(self.root, record["id"])
        with self.assertRaises(self.memory.CandidateError):
            self.memory.accept(self.root, record["id"])


class ProfileUpsertTests(unittest.TestCase):
    def setUp(self):
        self.module = load_voice_mode()

    def test_new_field_is_appended_as_heading(self):
        text = self.module.upsert_profile_field("# 画像\n\n## 称呼\n测试用户\n", "表达风格", "先给结论")
        self.assertIn("## 称呼\n测试用户", text)
        self.assertIn("## 表达风格\n先给结论", text)

    def test_existing_field_is_replaced_in_place(self):
        original = "# 画像\n\n## 称呼\n老王\n\n## 表达风格\n啰嗦\n\n## 额外提示词\nX\n"
        updated = self.module.upsert_profile_field(original, "表达风格", "先给结论")
        self.assertIn("## 称呼\n老王", updated)
        self.assertIn("## 表达风格\n先给结论", updated)
        self.assertIn("## 额外提示词\nX", updated)
        self.assertNotIn("啰嗦", updated)

    def test_bullet_style_template_is_understood(self):
        template = "- language: zh\n- structure: conclusion-first\n\n## Notes\n"
        text = self.module.upsert_profile_field(template, "structure", "layered")
        self.assertIn("- structure: layered", text)
        self.assertNotIn("conclusion-first", text)

    def test_blank_template_becomes_a_real_profile(self):
        """Writing into the blank template must produce a readable profile."""
        blank = (SKILL_ROOT / "profiles" / "default.md").read_text(encoding="utf-8")
        text = self.module.upsert_profile_field(blank, "称呼", "测试用户")
        self.assertNotIn("当前没有记录用户画像", text)
        self.assertIn("## 称呼\n测试用户", text)


class LearnCommandTests(unittest.TestCase):
    def setUp(self):
        self.module = load_voice_mode()
        self.temp = tempfile.TemporaryDirectory(prefix="av-learn-cli-")
        self.addCleanup(self.temp.cleanup)
        self.skill = Path(self.temp.name) / "adaptive-voice"
        (self.skill / "scripts").mkdir(parents=True)
        (self.skill / "profiles").mkdir()
        (self.skill / "profiles" / "default.md").write_text(
            (SKILL_ROOT / "profiles" / "default.md").read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    def test_accept_writes_the_profile_and_the_hook_reads_it_back(self):
        record = self.module.note_candidate(
            "称呼", "测试用户", "我是测试用户", home=self.skill)
        outcome = self.module.accept_candidate(record["id"], home=self.skill)
        self.assertTrue(outcome["written"])
        saved = self.module.profile_text(home=self.skill)
        self.assertIn("## 称呼\n测试用户", saved)
        self.assertIn("测试用户", self.module.instruction("adaptive", home=self.skill))

    def test_dry_run_previews_without_touching_anything(self):
        record = self.module.note_candidate("称呼", "测试用户", "我是测试用户", home=self.skill)
        before = (self.skill / "profiles" / "default.md").read_text(encoding="utf-8")
        outcome = self.module.accept_candidate(record["id"], home=self.skill, dry_run=True)
        self.assertFalse(outcome["written"])
        self.assertIn("测试用户", outcome["preview"])
        self.assertEqual(
            (self.skill / "profiles" / "default.md").read_text(encoding="utf-8"), before)
        self.assertEqual(self.module.pending_candidates(home=self.skill), [])

    def test_agent_scoped_accept_does_not_touch_default(self):
        record = self.module.note_candidate("称呼", "专属", "叫你小专", home=self.skill)
        before = (self.skill / "profiles" / "default.md").read_text(encoding="utf-8")
        outcome = self.module.accept_candidate(
            record["id"], home=self.skill, agent_id="codex")
        self.assertTrue(outcome["written"])
        self.assertEqual(
            (self.skill / "profiles" / "default.md").read_text(encoding="utf-8"), before)
        self.assertIn("专属",
                      (self.skill / "profiles" / "agents" / "codex.md").read_text(encoding="utf-8"))


class LearnCliTests(unittest.TestCase):
    """The CLI itself must work, since accept may never require a GUI."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="av-learn-sub-")
        self.addCleanup(self.temp.cleanup)
        self.skill = Path(self.temp.name) / "adaptive-voice"
        (self.skill / "scripts").mkdir(parents=True)
        (self.skill / "profiles").mkdir()
        (self.skill / "profiles" / "default.md").write_text(
            (SKILL_ROOT / "profiles" / "default.md").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        for name in ("voice_mode.py", "profile_memory.py"):
            (self.skill / "scripts" / name).write_bytes((SCRIPTS / name).read_bytes())

    def run_cli(self, *arguments):
        return subprocess.run(
            [sys.executable, "-I", str(self.skill / "scripts" / "voice_mode.py"), *arguments],
            capture_output=True, encoding="utf-8", timeout=60,
            env={"PATH": "/usr/bin:/bin", "HOME": str(self.temp.name)},
        )

    def test_note_pending_accept_round_trip(self):
        for evidence in ("先说结论", "结论放前面", "先给结论再说细节"):
            done = self.run_cli("learn", "note", "--field", "表达风格",
                                "--proposed", "先给结论", "--evidence", evidence, "--json")
            self.assertEqual(done.returncode, 0, done.stderr)
        pending = self.run_cli("learn", "pending", "--json")
        self.assertEqual(pending.returncode, 0, pending.stderr)
        records = json.loads(pending.stdout)["candidates"]
        self.assertEqual(len(records), 1)
        candidate = records[0]
        self.assertEqual(candidate["occurrences"], 3)

        accepted = self.run_cli("learn", "accept", candidate["id"], "--json")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertTrue(json.loads(accepted.stdout)["persisted"])
        saved = (self.skill / "profiles" / "default.md").read_text(encoding="utf-8")
        self.assertIn("## 表达风格\n先给结论", saved)

    def test_missing_evidence_fails_with_a_reason(self):
        done = self.run_cli("learn", "note", "--field", "称呼", "--proposed", "测试用户")
        self.assertEqual(done.returncode, 2)
        self.assertIn("证据", done.stdout + done.stderr)

    def test_reject_keeps_the_profile_untouched(self):
        noted = self.run_cli("learn", "note", "--field", "称呼", "--proposed", "测试用户",
                             "--evidence", "我是测试用户", "--json")
        candidate_id = json.loads(noted.stdout)["candidate"]["id"]
        rejected = self.run_cli("learn", "reject", candidate_id, "--json")
        self.assertEqual(rejected.returncode, 0, rejected.stderr)
        saved = (self.skill / "profiles" / "default.md").read_text(encoding="utf-8")
        self.assertNotIn("## 称呼", saved)

    def test_home_flag_keeps_every_learn_command_inside_that_directory(self):
        """Every learn subcommand must honour --home, including accept."""
        elsewhere = Path(self.temp.name) / "other-skill"
        (elsewhere / "profiles").mkdir(parents=True)
        (elsewhere / "profiles" / "default.md").write_text(
            (SKILL_ROOT / "profiles" / "default.md").read_text(encoding="utf-8"),
            encoding="utf-8")
        local_before = (self.skill / "profiles" / "default.md").read_text(encoding="utf-8")

        noted = self.run_cli("learn", "note", "--home", str(elsewhere),
                             "--field", "称呼", "--proposed", "测试用户",
                             "--evidence", "我是测试用户", "--json")
        self.assertEqual(noted.returncode, 0, noted.stderr)
        candidate_id = json.loads(noted.stdout)["candidate"]["id"]

        pending = self.run_cli("learn", "pending", "--home", str(elsewhere), "--json")
        self.assertEqual(len(json.loads(pending.stdout)["candidates"]), 0,
                         "单次信号不该达到阈值")

        accepted = self.run_cli("learn", "accept", candidate_id, "--home", str(elsewhere),
                                "--json")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertTrue(json.loads(accepted.stdout)["persisted"])
        self.assertIn("## 称呼\n测试用户",
                      (elsewhere / "profiles" / "default.md").read_text(encoding="utf-8"))
        self.assertEqual(
            (self.skill / "profiles" / "default.md").read_text(encoding="utf-8"), local_before,
            "--home 之外的画像不得被写入")


class StandaloneOnlyTests(unittest.TestCase):
    def test_learn_modules_import_nothing_from_agentrelay(self):
        for name in ("voice_mode.py", "profile_memory.py"):
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            for forbidden in ("config_server", "agent_targets", "delivery_audit",
                              "page_verification", "approval_policy", "json_write"):
                with self.subTest(module=name, forbidden=forbidden):
                    self.assertNotIn(f"import {forbidden}", source)
                    self.assertNotIn(f"from {forbidden}", source)

    def test_learn_ignores_the_shared_mode_when_it_is_not_adaptive(self):
        """The judge instruction must never be injected in normal mode."""
        module = load_voice_mode()
        self.assertEqual(module.learn_hint(), "")

    def test_user_data_is_not_committed(self):
        """A candidate pool holds personal quotes; it must stay out of git."""
        ignored = (SKILL_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("profiles/.candidates.jsonl", ignored)
        self.assertIn("profiles/.candidates-archive.jsonl", ignored)


if __name__ == "__main__":
    unittest.main()