#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ID = "datawhale-review-gate@datawhale-review-gate"
BUNDLED_SKILL = "datawhale-review-gate:write-chinese-tutorials"


class CodexIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        codex = shutil.which("codex")
        if codex is None:
            if os.environ.get("CI", "").lower() == "true":
                self.fail("CI must install the Codex CLI before running integration tests")
            self.skipTest("Codex CLI is not installed on PATH")
        self.codex = codex

    def run_codex(self, args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self.codex, *args],
            text=True,
            capture_output=True,
            env=env,
            timeout=60,
            check=False,
        )

    def test_repository_marketplace_installs_and_exposes_bundled_skill(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            env = os.environ.copy()
            env["CODEX_HOME"] = home
            marketplace = self.run_codex(["plugin", "marketplace", "add", str(ROOT), "--json"], env)
            self.assertEqual(marketplace.returncode, 0, marketplace.stderr)
            installed = self.run_codex(["plugin", "add", PLUGIN_ID, "--json"], env)
            self.assertEqual(installed.returncode, 0, installed.stderr)

            listed = self.run_codex(["plugin", "list", "--json"], env)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            entries = json.loads(listed.stdout)["installed"]
            item = next(entry for entry in entries if entry["pluginId"] == PLUGIN_ID)
            expected_version = json.loads(
                (ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
            )["version"]
            self.assertEqual(item["version"], expected_version)
            self.assertTrue(item["enabled"])

            prompt = self.run_codex(["debug", "prompt-input", "检查插件 skill"], env)
            self.assertEqual(prompt.returncode, 0, prompt.stderr)
            self.assertIn(BUNDLED_SKILL, prompt.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
