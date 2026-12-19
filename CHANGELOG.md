# Changelog

All notable changes use [Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-12-19

### Changed

- Approval now binds the current `write-chinese-tutorials` skill instead of a checklist maintained by this plugin.
- The skill version covers `SKILL.md` and active files under `references/`, excluding local backups and caches.
- A change to the writing skill invalidates both pending review requests and issued approvals.
- Missing writing-skill files fail closed.
- The companion skill now defines only submission workflow and points to `$write-chinese-tutorials` as the writing standard.
- Added repository-level plugin metadata, a Codex marketplace manifest, installation and security documentation, CI, and project metadata tests.
- Unsupported locking platforms now fail closed instead of letting the hook error before returning a denial.

## [1.0.0] - 2026-12-19

### Added

- Initial Codex review gate for `whale editor push` and `whale editor changes undo`.
- Content-bound, single-use approval submitted by the user.
- Fail-closed checks for malformed commands, compound shell commands, stale content, and missing state.
- Audit log and 18 automated tests.
