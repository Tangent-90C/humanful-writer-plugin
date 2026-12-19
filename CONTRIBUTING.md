# Contributing

Thanks for helping improve Datawhale Review Gate.

## Before opening a pull request

Run the full test suite:

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Keep each pull request focused on one behavior change. Include a regression test whenever you change command parsing, digest calculation, approval state, user-prompt handling, or fail-closed behavior.

## Design constraints

- Keep approval bound to both the course contents and the current `write-chinese-tutorials` skill.
- Keep approvals single-use and tied to the real user prompt.
- Fail closed when required files, locks, or state are unavailable.
- Never store course contents, message text, tokens, or whale credentials in the audit log.
- Do not add a second writing checklist. Writing criteria belong in `write-chinese-tutorials`.
- Do not weaken compound-command or shell-indirection checks without tests showing the boundary remains safe.
- Preserve the documented scope. Browser clicks and commands run outside Codex are not covered by this plugin.

## Documentation and releases

Update `CHANGELOG.md` and the version fields in `.codex-plugin/plugin.json` for user-visible releases. Update `README.md` and `INSTALL.md` when installation, trust, or supported-platform behavior changes.

Use semantic versioning. A change that can invalidate existing approval records or require new hook trust deserves a clear changelog entry.
