# Repository instructions

When changing this repository:

- Run `python3 -m unittest discover -s tests -p 'test_*.py' -v` before finishing.
- Keep the hook fail closed. Missing files, unsupported locking, malformed input, and state errors must deny the submission.
- Approval must stay bound to the course digest, the active `write-chinese-tutorials` skill digest, the session, and one command use.
- Never store course content, user message text, credentials, or `.whale/` data in state or logs.
- Do not copy the `write-chinese-tutorials` writing rubric into this repository. Link to that skill as the single standard.
- Update `CHANGELOG.md` and `.codex-plugin/plugin.json` together for user-visible releases.
- Keep `README.md`, `INSTALL.md`, `GUARANTEE.md`, and tests consistent with hook behavior.
