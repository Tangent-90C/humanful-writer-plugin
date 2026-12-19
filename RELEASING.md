# Releasing

This repository is installed directly as a Codex plugin. A release is a Git tag plus a matching plugin version.

1. Update the version in `.codex-plugin/plugin.json`.
2. Move the unreleased notes in `CHANGELOG.md` under the new dated version.
3. Run the full checks.

   ```bash
   python3 -m unittest discover -s tests -p 'test_*.py' -v
   ```

4. Test installation in an isolated Codex home.

   ```bash
   export CODEX_HOME="$(mktemp -d)"
   codex plugin marketplace add /absolute/path/to/datawhale-review-gate
   codex plugin add datawhale-review-gate@datawhale-review-gate
   codex plugin list
   ```

5. Commit the release and create a signed or annotated tag such as `v1.1.0`.
6. Publish the Git repository and release notes.

Do not change hook behavior or the version without noting the new hook trust requirement in the release notes. Codex asks users to review hook changes before running an updated hook.
