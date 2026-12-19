#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
GATE = PLUGIN / "hooks" / "review_gate.py"
CHECK_IDS = ["C01", "C02", "C03"]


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
        (self.skill_dir / "SKILL.md").write_text(
            "# write-chinese-tutorials\n\n"
            "## 提交前逐项确认\n\n"
            "- [ ] **C01　读者起点**　只使用读者已经看到的条件。\n"
            "- [ ] **C02　细节作用**　细节要说明因果或提供依据。\n"
            "- [ ] **C03　真实证据**　未验证的内容必须标明。\n",
            encoding="utf-8",
        )
        (self.skill_dir / "references" / "examples.md").write_text("# examples\n", encoding="utf-8")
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

    def payload(self, command: str, session: str = "session-a", cwd: str | None = None) -> dict:
        return {
            "session_id": session,
            "cwd": cwd or str(self.course),
            "tool_name": "Bash",
            "tool_input": {"command": command},
        }

    def deny_reason(self, result: dict | None) -> str:
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        return result["hookSpecificOutput"]["permissionDecisionReason"]

    def checks(
        self,
        status: str = "pass",
        evidence_prefix: str = "已核对 lesson.md 对应段落",
    ) -> list[dict[str, str]]:
        return [
            {
                "id": item_id,
                "status": status,
                "evidence": f"{item_id}：{evidence_prefix}。",
            }
            for item_id in CHECK_IDS
        ]

    def submit_review(
        self,
        checks: list[dict[str, object]],
        session: str = "session-a",
    ) -> dict | None:
        review_json = json.dumps({"checks": checks}, ensure_ascii=False)
        command = (
            f"python3 {shlex.quote(str(GATE))} submit-review --json "
            f"{shlex.quote(review_json)}"
        )
        return self.run_gate("pre-tool-use", self.payload(command, session=session))

    def request_review(
        self,
        command: str = "whale editor push -m ok",
        session: str = "session-a",
    ) -> str:
        denied = self.run_gate("pre-tool-use", self.payload(command, session=session))
        return self.deny_reason(denied)

    def complete_review(
        self,
        command: str = "whale editor push -m ok",
        session: str = "session-a",
        checks: list[dict[str, object]] | None = None,
    ) -> None:
        self.request_review(command, session)
        submitted = self.submit_review(checks or self.checks(), session)
        self.assertIsNone(submitted)

    def test_push_requires_checklist_not_chat_approval(self) -> None:
        reason = self.request_review()
        self.assertIn("逐项", reason)
        self.assertIn("C01", reason)
        self.assertIn("C03", reason)
        self.assertIn("Datawhale 编辑器", reason)
        self.assertNotIn("批准发布", reason)

    def test_complete_checklist_allows_one_matching_push(self) -> None:
        self.complete_review()
        first = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.assertIsNone(first)
        second = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.deny_reason(second)

    def test_missing_checklist_item_is_blocked(self) -> None:
        self.request_review()
        result = self.submit_review(self.checks()[:-1])
        self.assertIn("C03", self.deny_reason(result))
        self.deny_reason(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_invalid_status_or_generic_evidence_is_blocked(self) -> None:
        self.request_review()
        failed = self.checks()
        failed[0]["status"] = "fail"
        self.assertIn("pass、fixed 或 not_applicable", self.deny_reason(self.submit_review(failed)))

        generic = self.checks()
        generic[0]["evidence"] = "已检查"
        self.assertIn("太空泛", self.deny_reason(self.submit_review(generic)))

    def test_not_applicable_needs_specific_reason(self) -> None:
        self.request_review()
        checks = self.checks()
        checks[0] = {
            "id": "C01",
            "status": "not_applicable",
            "evidence": "本次只改截图裁切，不改标题和读者起点。",
        }
        self.assertIsNone(self.submit_review(checks))
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_changed_command_cannot_reuse_checklist(self) -> None:
        self.complete_review("whale editor push -m first")
        self.deny_reason(
            self.run_gate("pre-tool-use", self.payload("whale editor push -m second"))
        )
        self.deny_reason(
            self.run_gate("pre-tool-use", self.payload("whale editor push -m first"))
        )

    def test_file_change_invalidates_review(self) -> None:
        self.complete_review()
        (self.course / "lesson.md").write_text("第二版\n", encoding="utf-8")
        self.deny_reason(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_file_change_before_submission_invalidates_pending(self) -> None:
        self.request_review()
        (self.course / "lesson.md").write_text("第二版\n", encoding="utf-8")
        result = self.submit_review(self.checks())
        self.assertIn("已经变化", self.deny_reason(result))
        self.complete_review()
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_skill_change_invalidates_pending_and_completed_review(self) -> None:
        self.request_review()
        with (self.skill_dir / "SKILL.md").open("a", encoding="utf-8") as handle:
            handle.write("\n补充规则。\n")
        self.assertIn("已经变化", self.deny_reason(self.submit_review(self.checks())))

        self.complete_review()
        (self.skill_dir / "references" / "examples.md").write_text("# changed\n", encoding="utf-8")
        self.deny_reason(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_whale_metadata_does_not_invalidate_review(self) -> None:
        self.complete_review()
        (self.course / ".whale" / "metadata.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_concurrent_push_consumes_checklist_only_once(self) -> None:
        self.complete_review()
        raw = json.dumps(self.payload("whale editor push -m ok"), ensure_ascii=False)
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
            stdout, stderr = process.communicate(raw, timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            outputs.append(stdout.strip())
        self.assertEqual(sum(1 for output in outputs if not output), 1, outputs)
        self.assertEqual(sum(1 for output in outputs if output), 1, outputs)

    def test_compound_and_wrapped_commands_are_denied(self) -> None:
        for command in (
            f"cd {self.course} && whale editor push -m ok",
            "bash -c 'whale editor push -m ok'",
        ):
            with self.subTest(command=command):
                self.assertIn(
                    "复合或间接",
                    self.deny_reason(self.run_gate("pre-tool-use", self.payload(command))),
                )

    def test_read_only_preview_and_template_text_are_allowed(self) -> None:
        for command in (
            "echo 'whale editor push -m ok'",
            "rg 'whale editor push' .",
            "whale editor diff --json",
            "whale editor push --help",
            "whale editor push --dry-run -m preview",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.run_gate("pre-tool-use", self.payload(command)))

    def test_npx_push_is_guarded(self) -> None:
        result = self.run_gate(
            "pre-tool-use",
            self.payload("npx -y @datawhale/whale-cli@latest editor push -m ok"),
        )
        self.assertIn("逐项", self.deny_reason(result))

    def test_dir_option_selects_the_course_being_reviewed(self) -> None:
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        payload = self.payload(f"whale editor push --dir {self.course} -m ok", cwd=str(outside))
        reason = self.deny_reason(self.run_gate("pre-tool-use", payload))
        self.assertIn("lesson.md", reason)
        self.assertIn(str(self.course), reason)

    def test_malformed_submit_review_command_is_denied(self) -> None:
        self.request_review()
        command = (
            f"python3 {shlex.quote(str(GATE))} submit-review --json "
            f"{shlex.quote('{}')} && echo injected"
        )
        self.assertIn("单独一条命令", self.deny_reason(self.run_gate("pre-tool-use", self.payload(command))))

    def test_audit_does_not_store_checklist_evidence(self) -> None:
        secret = "PRIVATE-EVIDENCE-CONTENT"
        self.complete_review(checks=self.checks(evidence_prefix=secret))
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))
        audit = (self.state / "audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret, audit)
        records = [json.loads(line) for line in audit.splitlines()]
        self.assertTrue(any(record.get("decision") == "accepted" for record in records))
        self.assertTrue(any(record.get("decision") == "allowed_after_checklist" for record in records))

    def test_malformed_hook_input_fails_closed(self) -> None:
        self.deny_reason(self.run_gate("pre-tool-use", "not-json"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
