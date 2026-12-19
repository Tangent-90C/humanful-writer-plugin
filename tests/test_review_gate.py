#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
GATE = PLUGIN / "hooks" / "review_gate.py"
PHRASE = re.compile(r"批准(?:发布|撤销) ([0-9a-f]{12})")


class GateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.course = base / "course"
        self.course.mkdir()
        (self.course / ".whale").mkdir()
        (self.course / "lesson.md").write_text("第一版\n", encoding="utf-8")
        self.skill_dir = base / "skills" / "write-chinese-tutorials"
        (self.skill_dir / "references").mkdir(parents=True)
        (self.skill_dir / "SKILL.md").write_text("# write-chinese-tutorials\n规则一\n", encoding="utf-8")
        (self.skill_dir / "references" / "examples.md").write_text("# examples\n案例一\n", encoding="utf-8")
        self.state = base / "state"
        self.fake_whale = base / "whale"
        self.fake_whale.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' '{\"ok\":true,\"documents\":[{\"path\":\"lesson.md\",\"ops\":{\"replace\":1},\"deleted\":0}],\"created\":[],\"images\":{\"count\":0},\"problems\":[],\"warnings\":[]}'\n",
            encoding="utf-8",
        )
        self.fake_whale.chmod(0o755)
        self.env = os.environ.copy()
        self.env["DATAWHALE_REVIEW_GATE_STATE"] = str(self.state)
        self.env["DATAWHALE_REVIEW_GATE_WHALE"] = str(self.fake_whale)
        self.env["DATAWHALE_REVIEW_GATE_RUBRIC"] = str(self.skill_dir)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_gate(self, mode: str, payload: dict | str) -> dict | None:
        raw = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        result = subprocess.run(
            [sys.executable, str(GATE), mode],
            input=raw,
            text=True,
            capture_output=True,
            env=self.env,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout.strip():
            return None
        return json.loads(result.stdout)

    def payload(self, command: str, tool_input_extra: dict | None = None) -> dict:
        tool_input = {"command": command}
        if tool_input_extra:
            tool_input.update(tool_input_extra)
        return {
            "session_id": "session-a",
            "cwd": str(self.course),
            "tool_name": "Bash",
            "tool_input": tool_input,
        }

    def deny_reason(self, result: dict | None) -> str:
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        return result["hookSpecificOutput"]["permissionDecisionReason"]

    def request_and_approve(self, command: str = "whale editor push -m ok") -> str:
        denied = self.run_gate("pre-tool-use", self.payload(command))
        reason = self.deny_reason(denied)
        match = PHRASE.search(reason)
        self.assertIsNotNone(match, reason)
        assert match is not None
        short = match.group(1)
        approved = self.run_gate(
            "user-prompt",
            {
                "session_id": "session-a",
                "cwd": str(self.course),
                "prompt": f"批准发布 {short}",
            },
        )
        self.assertIn("hookSpecificOutput", approved)
        return short

    def test_unapproved_push_is_denied_and_never_runs(self) -> None:
        result = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        reason = self.deny_reason(result)
        self.assertIn("尚未", reason.replace("没有", "尚未"))
        self.assertIn("批准发布", reason)
        self.assertIn("lesson.md", reason)

    def test_direct_push_allowed_once_after_real_user_prompt(self) -> None:
        self.request_and_approve()
        first = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.assertIsNone(first)
        second = self.run_gate("pre-tool-use", self.payload("whale editor push -m again"))
        self.assertIsNotNone(second)
        self.deny_reason(second)

    def test_request_names_write_chinese_tutorials_as_the_rubric(self) -> None:
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        reason = self.deny_reason(denied)
        self.assertIn("write-chinese-tutorials", reason)
        self.assertIn("SKILL.md", reason)
        self.assertIn("插件内置", reason)
        self.assertIn("datawhale-review-gate:write-chinese-tutorials", reason)

    def test_default_rubric_comes_from_the_plugin_snapshot(self) -> None:
        original = self.env.pop("DATAWHALE_REVIEW_GATE_RUBRIC", None)
        self.env.pop("PLUGIN_ROOT", None)
        self.env.pop("CLAUDE_PLUGIN_ROOT", None)
        self.env["CODEX_HOME"] = str(Path(self.temp.name) / "unrelated-codex-home")
        try:
            denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
            reason = self.deny_reason(denied)
            bundled = PLUGIN / "skills" / "write-chinese-tutorials" / "SKILL.md"
            self.assertIn(str(bundled), reason)
            self.assertNotIn("unrelated-codex-home", reason)
        finally:
            if original is not None:
                self.env["DATAWHALE_REVIEW_GATE_RUBRIC"] = original

    def test_missing_write_chinese_tutorials_fails_closed(self) -> None:
        original = self.env["DATAWHALE_REVIEW_GATE_RUBRIC"]
        self.env["DATAWHALE_REVIEW_GATE_RUBRIC"] = str(self.skill_dir.parent / "missing-skill")
        try:
            denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
            reason = self.deny_reason(denied)
            self.assertIn("找不到插件内置的审批依据", reason)
        finally:
            self.env["DATAWHALE_REVIEW_GATE_RUBRIC"] = original

    def test_skill_change_invalidates_pending_approval(self) -> None:
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        short = PHRASE.search(self.deny_reason(denied)).group(1)
        (self.skill_dir / "references" / "examples.md").write_text("# examples\n新版案例\n", encoding="utf-8")
        stale = self.run_gate(
            "user-prompt",
            {"session_id": "session-a", "cwd": str(self.course), "prompt": f"批准发布 {short}"},
        )
        self.assertEqual(stale["decision"], "block")
        self.assertIn("失效", stale["reason"])

    def test_skill_change_invalidates_issued_approval(self) -> None:
        self.request_and_approve()
        (self.skill_dir / "SKILL.md").write_text("# write-chinese-tutorials\n规则已更新\n", encoding="utf-8")
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.deny_reason(denied)

    def test_wrong_user_digest_does_not_approve(self) -> None:
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.deny_reason(denied)
        wrong = self.run_gate(
            "user-prompt",
            {"session_id": "session-a", "cwd": str(self.course), "prompt": "批准发布 000000000000"},
        )
        self.assertEqual(wrong["decision"], "block")
        still_denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.deny_reason(still_denied)

    def test_file_change_invalidates_pending_request(self) -> None:
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        short = PHRASE.search(self.deny_reason(denied)).group(1)
        (self.course / "lesson.md").write_text("第二版\n", encoding="utf-8")
        stale = self.run_gate(
            "user-prompt",
            {"session_id": "session-a", "cwd": str(self.course), "prompt": f"批准发布 {short}"},
        )
        self.assertEqual(stale["decision"], "block")
        self.assertIn("失效", stale["reason"])

    def test_file_change_invalidates_issued_approval(self) -> None:
        self.request_and_approve()
        (self.course / "lesson.md").write_text("批准后又被改了\n", encoding="utf-8")
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.deny_reason(denied)

    def test_changed_command_cannot_reuse_approval(self) -> None:
        self.request_and_approve("whale editor push -m approved-message")
        denied = self.run_gate(
            "pre-tool-use",
            self.payload("whale editor push -m changed-message"),
        )
        self.deny_reason(denied)

    def test_concurrent_attempts_consume_approval_only_once(self) -> None:
        self.request_and_approve()
        payload = json.dumps(
            self.payload("whale editor push -m ok"), ensure_ascii=False
        )
        processes = [
            subprocess.Popen(
                [sys.executable, str(GATE), "pre-tool-use"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=self.env,
            )
            for _ in range(2)
        ]
        outputs = []
        for process in processes:
            stdout, stderr = process.communicate(payload, timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            outputs.append(stdout.strip())
        allowed = [output for output in outputs if not output]
        denied = [output for output in outputs if output]
        self.assertEqual(len(allowed), 1, outputs)
        self.assertEqual(len(denied), 1, outputs)
        self.assertEqual(
            json.loads(denied[0])["hookSpecificOutput"]["permissionDecision"],
            "deny",
        )

    def test_whale_metadata_does_not_change_course_digest(self) -> None:
        denied = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        short = PHRASE.search(self.deny_reason(denied)).group(1)
        (self.course / ".whale" / "metadata.json").write_text("{}", encoding="utf-8")
        approved = self.run_gate(
            "user-prompt",
            {"session_id": "session-a", "cwd": str(self.course), "prompt": f"批准发布 {short}"},
        )
        self.assertIn("hookSpecificOutput", approved)
        self.assertIsNone(
            self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        )

    def test_dir_option_selects_the_course_being_approved(self) -> None:
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        payload = {
            "session_id": "session-a",
            "cwd": str(outside),
            "tool_name": "Bash",
            "tool_input": {
                "command": f"whale editor push --dir {self.course} -m ok"
            },
        }
        denied = self.run_gate("pre-tool-use", payload)
        reason = self.deny_reason(denied)
        self.assertIn("lesson.md", reason)
        self.assertIn(str(self.course), reason)

    def test_compound_command_cannot_consume_approval(self) -> None:
        self.request_and_approve()
        compound = self.run_gate(
            "pre-tool-use",
            self.payload(f"cd {self.course} && whale editor push -m ok"),
        )
        reason = self.deny_reason(compound)
        self.assertIn("复合或间接", reason)
        direct = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.assertIsNone(direct)

    def test_shell_wrapped_push_is_denied(self) -> None:
        result = self.run_gate(
            "pre-tool-use",
            self.payload("bash -c 'whale editor push -m ok'"),
        )
        reason = self.deny_reason(result)
        self.assertIn("复合或间接", reason)

    def test_template_text_and_read_only_whale_are_not_blocked(self) -> None:
        for command in (
            "echo 'whale editor push -m ok'",
            "rg 'whale editor push' .",
            "whale editor diff --json",
            "whale editor push --help",
            "whale editor push --dry-run -m preview",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.run_gate("pre-tool-use", self.payload(command)))

    def test_environment_or_variable_indirection_is_denied(self) -> None:
        for command in (
            "FOO=1 whale editor push -m ok",
            "whale editor push $EXTRA_ARGS",
            "whale editor push --dir '*' -m ok",
        ):
            with self.subTest(command=command):
                result = self.run_gate("pre-tool-use", self.payload(command))
                self.deny_reason(result)

    def test_npx_push_is_guarded(self) -> None:
        result = self.run_gate(
            "pre-tool-use",
            self.payload("npx -y @datawhale/whale-cli@latest editor push -m ok"),
        )
        self.deny_reason(result)

    def test_undo_uses_its_own_phrase_and_kind(self) -> None:
        denied = self.run_gate(
            "pre-tool-use",
            self.payload("whale editor changes undo 68553170-3b90-838b-9f36-4f767e7801bd"),
        )
        reason = self.deny_reason(denied)
        self.assertIn("批准撤销", reason)

    def test_no_pending_request_blocks_stray_approval(self) -> None:
        result = self.run_gate(
            "user-prompt",
            {"session_id": "session-a", "cwd": str(self.course), "prompt": "批准发布 123456789abc"},
        )
        self.assertEqual(result["decision"], "block")

    def test_malformed_pre_tool_input_fails_closed(self) -> None:
        result = self.run_gate("pre-tool-use", "not-json")
        self.deny_reason(result)

    def test_audit_does_not_store_command_or_message(self) -> None:
        secret = "TOPSECRET-COURSE-MESSAGE"
        denied = self.run_gate("pre-tool-use", self.payload(f"whale editor push -m {secret}"))
        short = PHRASE.search(self.deny_reason(denied)).group(1)
        self.run_gate(
            "user-prompt",
            {"session_id": "session-a", "cwd": str(self.course), "prompt": f"批准发布 {short}"},
        )
        audit = (self.state / "audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret, audit)
        self.assertIn('"decision": "approved"', audit)
        records = [json.loads(line) for line in audit.splitlines()]
        self.assertTrue(any(len(record.get("command_digest", "")) == 64 for record in records))


if __name__ == "__main__":
    unittest.main(verbosity=2)
