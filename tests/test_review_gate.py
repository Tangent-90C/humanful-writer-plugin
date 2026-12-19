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
SOURCE_ID_RE = re.compile(r"^- `([0-9a-f]{12})`｜", re.MULTILINE)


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
        self.skill_text = (
            "---\n"
            "name: write-chinese-tutorials\n"
            "---\n\n"
            "# 中文技术教程写作与审查\n\n"
            "## 一、核心写作原则\n\n"
            "**站在第一次读到这里的人身边。** 只使用读者已经看到的条件。\n\n"
            "- 必要细节要解释因果或提供判断依据。\n\n"
            "## 二、设计一篇教程\n\n"
            "**按理解所需的先后顺序安排章节。** 必要知识出现在用到之前。\n\n"
            "## 三、写好一段讲解\n\n"
            "**沿着行动者讲。** 分清模型、程序、助手和用户。\n\n"
            "## 六、历史案例索引\n\n"
            "- [01　示例](references/examples.md)\n\n"
            "## 七、提交前逐项确认\n\n"
            "本节只说明提交前确认流程，不作为写作规则。\n"
        )
        (self.skill_dir / "SKILL.md").write_text(self.skill_text, encoding="utf-8")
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

    def source_ids(self, reason: str) -> list[str]:
        return SOURCE_ID_RE.findall(reason)

    def checks(
        self,
        source_ids: list[str],
        status: str = "pass",
        evidence_prefix: str = "已核对 lesson.md 对应段落",
    ) -> list[dict[str, str]]:
        return [
            {
                "source_id": source_id,
                "status": status,
                "evidence": f"{source_id}：{evidence_prefix}。",
            }
            for source_id in source_ids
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
    ) -> list[str]:
        reason = self.request_review(command, session)
        source_ids = self.source_ids(reason)
        submitted = self.submit_review(checks or self.checks(source_ids), session)
        self.assertIsNone(submitted)
        return source_ids

    def test_push_uses_verbatim_skill_items_not_chat_approval(self) -> None:
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        self.assertEqual(len(source_ids), 4)
        self.assertIn("站在第一次读到这里的人身边。", reason)
        self.assertIn("必要细节要解释因果或提供判断依据。", reason)
        self.assertIn("Datawhale 编辑器", reason)
        self.assertNotIn("批准发布", reason)
        self.assertNotRegex(reason, r"\bC\d{2}\b")
        self.assertNotIn("本节只说明提交前确认流程", reason)
        self.assertNotIn("01　示例", reason)

    def test_complete_source_items_allow_one_matching_push(self) -> None:
        self.complete_review()
        first = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.assertIsNone(first)
        second = self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        self.deny_reason(second)

    def test_missing_source_item_is_blocked(self) -> None:
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        result = self.submit_review(self.checks(source_ids[:-1]))
        self.assertIn(source_ids[-1], self.deny_reason(result))
        self.deny_reason(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_invalid_status_or_generic_evidence_is_blocked(self) -> None:
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        failed = self.checks(source_ids)
        failed[0]["status"] = "fail"
        self.assertIn("pass、fixed 或 not_applicable", self.deny_reason(self.submit_review(failed)))

        generic = self.checks(source_ids)
        generic[0]["evidence"] = "已检查"
        self.assertIn("太空泛", self.deny_reason(self.submit_review(generic)))

    def test_not_applicable_needs_specific_reason(self) -> None:
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        checks = self.checks(source_ids)
        checks[0] = {
            "source_id": source_ids[0],
            "status": "not_applicable",
            "evidence": "本次只改截图裁切，不改动作者说明。",
        }
        self.assertIsNone(self.submit_review(checks))
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_changed_command_cannot_reuse_review(self) -> None:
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
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        (self.course / "lesson.md").write_text("第二版\n", encoding="utf-8")
        result = self.submit_review(self.checks(source_ids))
        self.assertIn("已经变化", self.deny_reason(result))
        self.complete_review()
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_skill_change_invalidates_pending_and_completed_review(self) -> None:
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        new_skill = self.skill_text.replace(
            "只使用读者已经看到的条件。",
            "只使用读者刚刚已经看到的条件。",
        )
        (self.skill_dir / "SKILL.md").write_text(new_skill, encoding="utf-8")
        self.assertIn("已经变化", self.deny_reason(self.submit_review(self.checks(source_ids))))

        self.complete_review()
        (self.skill_dir / "references" / "examples.md").write_text("# changed\n", encoding="utf-8")
        self.deny_reason(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_missing_skill_fails_closed(self) -> None:
        self.env["DATAWHALE_REVIEW_GATE_RUBRIC"] = str(self.skill_dir.parent / "missing")
        reason = self.deny_reason(
            self.run_gate("pre-tool-use", self.payload("whale editor push -m ok"))
        )
        self.assertIn("找不到插件内置的审查依据", reason)

    def test_whale_metadata_does_not_invalidate_review(self) -> None:
        self.complete_review()
        (self.course / ".whale" / "metadata.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))

    def test_concurrent_push_consumes_review_only_once(self) -> None:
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
        self.assertIn("逐字提取", self.deny_reason(result))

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

    def test_audit_does_not_store_evidence(self) -> None:
        secret = "PRIVATE-EVIDENCE-CONTENT"
        reason = self.request_review()
        source_ids = self.source_ids(reason)
        self.assertIsNone(self.submit_review(self.checks(source_ids, evidence_prefix=secret)))
        self.assertIsNone(self.run_gate("pre-tool-use", self.payload("whale editor push -m ok")))
        audit = (self.state / "audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret, audit)
        records = [json.loads(line) for line in audit.splitlines()]
        self.assertTrue(any(record.get("decision") == "accepted" for record in records))
        self.assertTrue(any(record.get("decision") == "allowed_after_source_review" for record in records))

    def test_malformed_hook_input_fails_closed(self) -> None:
        self.deny_reason(self.run_gate("pre-tool-use", "not-json"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
