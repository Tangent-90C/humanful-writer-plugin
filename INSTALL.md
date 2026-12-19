# Install

## Requirements

- Codex with plugin and lifecycle-hook support. This project is tested with Codex CLI 0.178.0.
- Python 3.10 or newer. The hook command calls `python3`.
- Linux or macOS with `fcntl` file locking. Unsupported platforms fail closed.
- `whale` on `PATH`.
- `write-chinese-tutorials` installed as a Codex skill. The default lookup path is `~/.codex/skills/write-chinese-tutorials/`.

## Install from a checkout

Keep the checkout in a stable location because the local marketplace points to it.

```bash
codex plugin marketplace add /absolute/path/to/datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

The plugin list should show `datawhale-review-gate@datawhale-review-gate`, version `1.1.0`, and `enabled: true`.

## Trust the hooks

Installing a plugin does not trust its non-managed hooks.

1. Start a new Codex session.
2. Run `/hooks`.
3. Inspect `PreToolUse` and `UserPromptSubmit` from `datawhale-review-gate@datawhale-review-gate`.
4. Trust both hooks.

In the Codex desktop app, use **Settings > Hooks**.

After trusting the hooks, verify that the plugin's skill is visible to Codex. The `$write-chinese-tutorials` skill must also be installed. If it is missing, the gate refuses submissions instead of skipping the review requirement.

## Verify the installation

Run the project tests:

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

The tests use temporary course and state directories. They do not submit anything to Datawhale.

## Update

Update the checkout first. The Codex installation cache is a copy, so reinstall after source changes.

```bash
codex plugin remove datawhale-review-gate@datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
```

Codex asks for hook trust again when hook definitions or scripts change. Open `/hooks` and review the updated definition.

## Uninstall

```bash
codex plugin remove datawhale-review-gate@datawhale-review-gate
```

The audit and temporary approval files are kept under `~/.local/state/datawhale-review-gate/` so that an uninstall does not erase the record. Remove that directory yourself only if you no longer need the audit trail.
