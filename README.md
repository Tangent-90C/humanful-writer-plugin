# Datawhale Review Gate

A Codex plugin that stops course changes from being submitted before the user has reviewed the actual diff and given one-time approval.

The writing standard is not duplicated in this repository. The gate binds the current `$write-chinese-tutorials` skill together with the course content it reviewed. If either changes, the approval becomes invalid.

## What it does

- Intercepts `whale editor push` and `whale editor changes undo` when Codex runs them through Bash.
- Denies an unapproved call and returns the course digest, writing-skill path and version digest, and the changes reported by `whale editor diff --json`.
- Accepts approval only from a real user prompt containing the exact one-time phrase.
- Consumes an approval after one matching command.
- Invalidates approval when any course file or active writing-skill file changes.
- Rejects compound commands, variables, sub-shells, shell wrappers, and indirect execution.
- Fails closed when the course, writing skill, lock, or gate state cannot be read.

See [GUARANTEE.md](GUARANTEE.md) for the full promise and scope.

## Requirements

- Codex CLI or desktop app with plugin and lifecycle-hook support. Verified with Codex CLI 0.178.0.
- Python 3.10 or newer on `PATH`.
- POSIX file locking, currently verified on Linux and intended for Linux and macOS.
- The `whale` CLI for Datawhale editor operations.
- The `write-chinese-tutorials` skill installed under `$CODEX_HOME/skills/write-chinese-tutorials/`, normally `~/.codex/skills/write-chinese-tutorials/`.

## Install

From this checkout:

```bash
codex plugin marketplace add /home/jianuo/CODE/datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

After publishing the repository, the marketplace command can use its Git address instead of a local path.

Open a new Codex session and run `/hooks`. Review the two hooks from `datawhale-review-gate@datawhale-review-gate` and trust them. In the desktop app, use **Settings > Hooks**. Installation alone does not trust a non-managed hook.

See [INSTALL.md](INSTALL.md) for verification, upgrade, and removal steps.

## Approval flow

1. Codex runs `whale editor diff --json` and reviews the change with `$write-chinese-tutorials`.
2. Codex shows the user the real changes, validation evidence, unverified items, and the gate's content and skill digests.
3. Codex tries `whale editor push -m ...` and the gate blocks it.
4. The user replies with the exact phrase printed by the gate, for example `批准发布 12ab34cd56ef`.
5. Codex can run the single blocked command once. The approval is then consumed.

The hook records course and skill digests, decisions, and timestamps in `~/.local/state/datawhale-review-gate/audit.jsonl`. It does not record course text, message text, or whale credentials.

## Scope and limits

The gate covers commands executed by Codex. It cannot stop a person or another program from running `whale` directly, and it cannot intercept the final **Apply** click in the Datawhale web editor. A shell script can also call `whale` internally after the gate has checked the outer command. A hard browser-level gate requires a browser extension or a server-side approval mechanism.

The gate can verify which course content and writing-skill version an approval was based on. It cannot mechanically prove that the model applied every judgment in `write-chinese-tutorials`. The user still needs to inspect the diff and validation evidence.

## Development

Run the tests with the Python standard library:

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Project layout:

```text
.codex-plugin/plugin.json          Codex plugin manifest
.agents/plugins/marketplace.json   Repository marketplace for one-command installs
plugin.json                        Portable plugin identity
hooks/hooks.json                   Codex lifecycle hook registration
hooks/review_gate.py               Review gate implementation
skills/datawhale-review-gate/      Submission workflow instructions
tests/                              Regression and manifest tests
GUARANTEE.md                       Behavior promise and threat boundary
INSTALL.md                         Install, verify, upgrade, and remove
CONTRIBUTING.md                    Contribution requirements
SECURITY.md                        Vulnerability reporting
```

Read [CONTRIBUTING.md](CONTRIBUTING.md) before changing hook behavior. Writing criteria belong in `write-chinese-tutorials`, not in a second checklist in this project.

## License

MIT. See [LICENSE](LICENSE).
