# Security Policy

## Supported versions

The latest minor release receives security fixes. The current supported release is `1.1.x`.

## Reporting a vulnerability

Report a bypass, approval-replay issue, secret leak, or command-parser weakness privately through the repository hosting service's security advisory feature. Do not open a public issue before a fix is available.

Include the Codex version, operating system, command that bypassed or weakened the gate, observed result, and a minimal reproduction. Do not include real whale tokens, `.whale/` files, course credentials, or private course content.

## Security boundary

The plugin protects Datawhale submission commands invoked through Codex Bash tool calls. It does not control direct terminal use, the final Apply action in the Datawhale web editor, or actions inside an arbitrary script launched by a single approved command. Read `GUARANTEE.md` for the full boundary.

## Hook trust

Codex does not run non-managed hooks until the user reviews and trusts their exact definition. Do not recommend bypassing that review process with `--dangerously-bypass-hook-trust` for normal use.
