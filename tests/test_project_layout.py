#!/usr/bin/env python3

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_json(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


class ProjectLayoutTest(unittest.TestCase):
    def test_plugin_manifests_share_identity(self) -> None:
        portable = load_json("plugin.json")
        codex = load_json(".codex-plugin/plugin.json")
        self.assertEqual(portable["name"], "datawhale-review-gate")
        self.assertEqual(codex["name"], portable["name"])
        self.assertRegex(codex["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(codex["license"], "MIT")
        self.assertTrue((ROOT / "LICENSE").is_file())

    def test_repository_marketplace_installs_root_plugin(self) -> None:
        marketplace = load_json(".agents/plugins/marketplace.json")
        self.assertEqual(marketplace["name"], "datawhale-review-gate")
        matches = [item for item in marketplace["plugins"] if item.get("name") == "datawhale-review-gate"]
        self.assertEqual(len(matches), 1)
        source = matches[0]["source"]
        self.assertEqual(source["source"], "local")
        self.assertEqual(source["path"], "./")
        self.assertEqual(matches[0]["policy"]["installation"], "AVAILABLE")

    def test_manifest_component_paths_exist(self) -> None:
        codex = load_json(".codex-plugin/plugin.json")
        self.assertTrue((ROOT / codex["skills"]).is_dir())
        self.assertTrue((ROOT / codex["hooks"]).is_file())
        hooks = load_json(codex["hooks"].lstrip("./"))
        events = hooks["hooks"]
        self.assertEqual(set(events), {"PreToolUse"})
        for entries in events.values():
            for entry in entries:
                for hook in entry["hooks"]:
                    self.assertEqual(hook["type"], "command")
                    self.assertIn("$PLUGIN_ROOT", hook["command"])
                    self.assertIn("review_gate.py", hook["command"])
        self.assertTrue((ROOT / "hooks" / "review_gate.py").is_file())
        self.assertTrue((ROOT / "skills" / "write-chinese-tutorials" / "SKILL.md").is_file())
        self.assertTrue((ROOT / "skills" / "write-chinese-tutorials" / "references" / "examples.md").is_file())
        self.assertTrue((ROOT / "skills" / "write-chinese-tutorials" / "agents" / "openai.yaml").is_file())
        self.assertEqual([path.name for path in (ROOT / "skills").iterdir()], ["write-chinese-tutorials"])

    def test_changelog_contains_current_version(self) -> None:
        version = load_json(".codex-plugin/plugin.json")["version"]
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, rf"(?m)^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$")

    def test_examples_index_matches_top_level_headings(self) -> None:
        examples = (ROOT / "skills" / "write-chinese-tutorials" / "references" / "examples.md").read_text(
            encoding="utf-8"
        )
        headings = re.findall(r"^## (.+)$", examples, flags=re.MULTILINE)
        intro = examples.split("\n## ", 1)[0]
        index_anchors = re.findall(r"^- \[[^\]]+\]\(#([^)]+)\)$", intro, flags=re.MULTILINE)

        def slug(heading: str) -> str:
            cleaned = re.sub(r"[^\w\s-]", "", heading.lower())
            return re.sub(r"\s+", "-", cleaned.strip())

        self.assertEqual(index_anchors, [slug(heading) for heading in headings])

    def test_skill_examples_do_not_embed_draft_provenance(self) -> None:
        examples = (ROOT / "skills" / "write-chinese-tutorials" / "references" / "examples.md").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("CC BY-SA", examples)
        self.assertNotIn("来源说明", examples)
        self.assertNotRegex(examples, r"文档 \d{3,}")
        self.assertNotRegex(examples, r"20\d{2} 年 \d{1,2} 月 \d{1,2} 日")

    def test_skill_links_resolve_to_example_headings(self) -> None:
        examples = (ROOT / "skills" / "write-chinese-tutorials" / "references" / "examples.md").read_text(
            encoding="utf-8"
        )
        skill = (ROOT / "skills" / "write-chinese-tutorials" / "SKILL.md").read_text(encoding="utf-8")
        headings = set(re.findall(r"^## (.+)$", examples, flags=re.MULTILINE))

        def slug(heading: str) -> str:
            cleaned = re.sub(r"[^\w\s-]", "", heading.lower())
            return re.sub(r"\s+", "-", cleaned.strip())

        anchors = re.findall(r"references/examples\.md#([^)]+)", skill)
        self.assertTrue(anchors)
        for anchor in anchors:
            self.assertIn(anchor, {slug(heading) for heading in headings}, anchor)

    def test_repository_community_files_exist(self) -> None:
        for relative in (
            "CONTRIBUTING.md",
            "SECURITY.md",
            "README.md",
            "INSTALL.md",
            "RELEASING.md",
            ".github/PULL_REQUEST_TEMPLATE.md",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
        ):
            self.assertTrue((ROOT / relative).is_file(), relative)

    def test_checklist_workflow_is_documented_without_chat_approval(self) -> None:
        implementation = (ROOT / "hooks" / "review_gate.py").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("submit-review", implementation)
        self.assertIn("not_applicable", implementation)
        self.assertIn("submit-review", readme)
        self.assertIn("Datawhale 编辑器", readme)
        self.assertNotIn("批准发布", implementation)
        self.assertNotIn("批准发布", readme)

    def test_bundled_skill_has_complete_checked_items(self) -> None:
        skill = (ROOT / "skills" / "write-chinese-tutorials" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        matches = re.findall(
            r"^- \[ \] \*\*(C\d{2})[　 ]+([^*]+)\*\*[　 ]+(.+)$",
            skill,
            flags=re.MULTILINE,
        )
        self.assertEqual([item[0] for item in matches], [f"C{i:02d}" for i in range(1, 18)])
        for item_id, title, requirement in matches:
            self.assertTrue(title.strip(), item_id)
            self.assertTrue(requirement.strip(), item_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
