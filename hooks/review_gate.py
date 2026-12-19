#!/usr/bin/env python3
"""Fail-closed review gate for Datawhale submissions made through Codex."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # Windows fails closed instead of skipping the hook.
    fcntl = None

PENDING_TTL_SECONDS = 30 * 60
APPROVAL_TTL_SECONDS = 30 * 60
MAX_DIFF_ITEMS = 30
SKIP_DIRS = {
    ".git",
    ".whale",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ipynb_checkpoints",
    "node_modules",
}
SKIP_FILES = {".DS_Store"}
SHELL_OPERATORS = {
    "&&", "||", ";", "|", "&", "(", ")", "<", ">", ">>", "<<", "<<<", "2>", "2>>", "&>", "&>>",
}
VALUE_OPTIONS = {
    "-m", "--message", "--dir", "--course", "--env", "--server", "--before", "--section",
}
PACKAGE_RE = re.compile(r"^@datawhale/whale-cli(?:@.+)?$")
APPROVAL_RE = re.compile(r"^\s*(批准发布|批准撤销)\s+([0-9a-f]{12})\s*[。.!！]?\s*$")
RUBRIC_ENV = "DATAWHALE_REVIEW_GATE_RUBRIC"
SKILL_RELATIVE_PATH = Path("skills") / "write-chinese-tutorials"


class GateError(Exception):
    """An expected failure that must deny the pending action."""


def state_root() -> Path:
    configured = os.environ.get("DATAWHALE_REVIEW_GATE_STATE")
    if configured:
        return Path(configured).expanduser()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "datawhale-review-gate"


def session_key(session_id: str) -> str:
    return hashlib.sha256((session_id or "local-session").encode("utf-8")).hexdigest()[:32]


@contextlib.contextmanager
def state_lock(root: Path) -> Iterator[None]:
    if fcntl is None:
        raise GateError("当前平台不支持 fcntl 文件锁，无法安全记录审查批准，拒绝提交")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(root, 0o700)
    lock_path = root / ".lock"
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        os.chmod(lock_path, 0o600)
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return None


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, sort_keys=True)
            handle.write("\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)


def append_audit(root: Path, event: dict[str, Any]) -> None:
    path = root / "audit.jsonl"
    record = {"time": int(time.time()), **event}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    os.chmod(path, 0o600)


def hook_input() -> dict[str, Any]:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise GateError("hook 输入不是有效 JSON") from exc
    if not isinstance(data, dict):
        raise GateError("hook 输入不是 JSON 对象")
    return data


def command_from_payload(payload: dict[str, Any]) -> str:
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, str):
        return tool_input
    if isinstance(tool_input, dict):
        for key in ("command", "cmd"):
            value = tool_input.get(key)
            if isinstance(value, str):
                return value
            if isinstance(value, list) and all(isinstance(item, str) for item in value):
                return shlex.join(value)
        if len(tool_input) == 1:
            value = next(iter(tool_input.values()))
            if isinstance(value, str):
                return value
    return ""


def workdir_from_payload(payload: dict[str, Any]) -> Path:
    tool_input = payload.get("tool_input")
    candidates: list[Any] = [payload.get("cwd")]
    if isinstance(tool_input, dict):
        candidates.extend([tool_input.get("workdir"), tool_input.get("cwd")])
    for value in candidates:
        if isinstance(value, str) and value:
            return Path(value).expanduser().resolve()
    return Path.cwd().resolve()


def _shell_segments(raw: str) -> tuple[list[list[str]], bool]:
    if any(marker in raw for marker in ("\n", "\r", "$", "`")):
        composite = True
    else:
        composite = False
    try:
        lexer = shlex.shlex(raw, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError as exc:
        raise GateError("无法安全解析命令，拒绝执行 Datawhale 提交") from exc

    segments: list[list[str]] = [[]]
    for token in tokens:
        if token in SHELL_OPERATORS or (token and set(token) <= set("();<>|&")):
            composite = True
            if segments[-1]:
                segments.append([])
        else:
            segments[-1].append(token)
    segments = [segment for segment in segments if segment]
    return segments, composite


def _strip_launchers(tokens: list[str]) -> tuple[list[str], bool]:
    tokens = list(tokens)
    wrapped = False
    while tokens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0]):
        wrapped = True
        tokens.pop(0)
    while tokens and tokens[0] in {"command", "exec", "nohup", "time"}:
        wrapped = True
        tokens.pop(0)
        while tokens and tokens[0].startswith("-"):
            tokens.pop(0)
    if tokens and tokens[0] == "env":
        wrapped = True
        tokens.pop(0)
        while tokens and (tokens[0].startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0])):
            tokens.pop(0)
    return tokens, wrapped


def _option_state(args: list[str], option_names: set[str]) -> dict[str, bool]:
    found = {name: False for name in option_names}
    index = 0
    while index < len(args):
        token = args[index]
        if token in found:
            found[token] = True
            index += 1
            continue
        if token in VALUE_OPTIONS:
            index += 2
            continue
        index += 1
    return found


def _dir_argument(tokens: list[str]) -> str | None:
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.startswith("--dir="):
            return token.split("=", 1)[1] or None
        if token == "--dir" and index + 1 < len(tokens):
            return tokens[index + 1]
        if token in VALUE_OPTIONS:
            index += 2
            continue
        index += 1
    return None


def _action_from_whale_args(args: list[str]) -> dict[str, Any] | None:
    for index, token in enumerate(args):
        if token != "editor":
            continue
        if index + 1 >= len(args):
            return None
        subcommand = args[index + 1]
        if subcommand == "push":
            rest = args[index + 2:]
            flags = _option_state(rest, {"--help", "-h", "--dry-run"})
            return {
                "kind": "push",
                "help": flags["--help"] or flags["-h"],
                "dry_run": flags["--dry-run"],
            }
        if subcommand == "changes" and index + 2 < len(args) and args[index + 2] == "undo":
            rest = args[index + 3:]
            flags = _option_state(rest, {"--help", "-h"})
            return {
                "kind": "undo",
                "help": flags["--help"] or flags["-h"],
                "dry_run": False,
            }
    return None


def _package_runner_rest(tokens: list[str]) -> list[str] | None:
    base = Path(tokens[0]).name.lower()
    package_index = None
    if base in {"npx", "pnpx", "bunx"}:
        package_index = next((i for i, token in enumerate(tokens[1:], 1) if PACKAGE_RE.match(token)), None)
    elif base in {"pnpm", "npm", "yarn"}:
        runner_index = 1
        if base in {"pnpm", "yarn"} and len(tokens) > 1 and tokens[1] == "dlx":
            runner_index = 2
        elif base == "npm" and len(tokens) > 1 and tokens[1] == "exec":
            runner_index = 2
        else:
            return None
        package_index = next(
            (i for i in range(runner_index, len(tokens)) if PACKAGE_RE.match(tokens[i].lstrip("="))),
            None,
        )
    if package_index is None:
        return None
    rest = tokens[package_index + 1:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    return rest


def _probable_hidden_guard(raw: str) -> bool:
    compact = " ".join(raw.split())
    return bool(
        re.search(r"\bwhale\b.*\beditor\s+(?:push|changes\s+undo)\b", compact)
        or re.search(r"@datawhale/whale-cli(?:@\S+)?.*\beditor\s+(?:push|changes\s+undo)\b", compact)
    )


def _find_actions(raw: str, depth: int = 0) -> tuple[list[dict[str, Any]], bool]:
    if depth > 3:
        if _probable_hidden_guard(raw):
            return [{"kind": "unknown", "help": False, "dry_run": False}], True
        return [], True

    segments, composite = _shell_segments(raw)
    actions: list[dict[str, Any]] = []
    for tokens in segments:
        tokens, wrapped = _strip_launchers(tokens)
        composite = composite or wrapped or len(segments) > 1
        if not tokens:
            continue
        executable = Path(tokens[0]).name.lower()
        if executable in {"bash", "sh", "zsh", "dash", "ksh"}:
            if "-c" in tokens:
                position = tokens.index("-c")
                if position + 1 < len(tokens):
                    nested_actions, _ = _find_actions(tokens[position + 1], depth + 1)
                    actions.extend(nested_actions)
                    if nested_actions:
                        composite = True
            continue
        if executable == "eval" and len(tokens) > 1:
            nested_actions, _ = _find_actions(" ".join(tokens[1:]), depth + 1)
            actions.extend(nested_actions)
            if nested_actions:
                composite = True
            continue

        rest: list[str] | None = None
        if executable in {"whale", "whale.exe"}:
            rest = tokens[1:]
        else:
            rest = _package_runner_rest(tokens)
        if rest is not None:
            action = _action_from_whale_args(rest)
            if action is not None:
                action["dir"] = _dir_argument(rest)
                actions.append(action)
            continue

        if executable in {"python", "python3", "node", "perl", "ruby"} and _probable_hidden_guard(raw):
            actions.append({"kind": "unknown", "help": False, "dry_run": False})
            composite = True

    return actions, composite


def find_guard_action(command: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]], bool]:
    actions, composite = _find_actions(command)
    guarded = [action for action in actions if action.get("kind") in {"push", "undo"}]
    if not guarded:
        if actions:
            return actions[0], actions, True
        return None, [], composite
    if len(actions) == 1:
        return guarded[0], actions, composite
    return guarded[0], actions, True


def nearest_course_root(start: Path) -> Path | None:
    candidate = start.resolve()
    if candidate.is_file():
        candidate = candidate.parent
    for directory in (candidate, *candidate.parents):
        if (directory / ".whale").is_dir():
            return directory
    return None


def target_course_root(payload: dict[str, Any], action: dict[str, Any]) -> Path:
    base = workdir_from_payload(payload)
    requested_dir = action.get("dir")
    if requested_dir and any(character in requested_dir for character in "*?[]"):
        raise GateError("课程目录参数含有通配符，无法确认批准对应哪一门课程")
    start = base / requested_dir if requested_dir and not Path(requested_dir).is_absolute() else Path(requested_dir) if requested_dir else base
    if not start.is_absolute():
        start = base / start
    root = nearest_course_root(start.expanduser())
    if root is None and requested_dir:
        root = nearest_course_root(base.expanduser())
    if root is None:
        raise GateError(f"无法从 {base} 定位含有 .whale 的课程目录，拒绝提交")
    return root


def course_digest(root: Path) -> str:
    digest = hashlib.sha256()
    try:
        for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
            dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS)
            for filename in sorted(filenames):
                if filename in SKIP_FILES:
                    continue
                path = Path(current) / filename
                relative = path.relative_to(root).as_posix()
                digest.update(relative.encode("utf-8"))
                digest.update(b"\0")
                if path.is_symlink():
                    digest.update(b"L")
                    digest.update(os.readlink(path).encode("utf-8", errors="surrogateescape"))
                else:
                    digest.update(b"F")
                    with path.open("rb") as handle:
                        while chunk := handle.read(1024 * 1024):
                            digest.update(chunk)
                digest.update(b"\0")
    except OSError as exc:
        raise GateError(f"无法计算课程内容摘要：{exc}") from exc
    return digest.hexdigest()


def rubric_skill_dir() -> Path:
    override = os.environ.get(RUBRIC_ENV)
    if override:
        return Path(override).expanduser().resolve()
    plugin_root = os.environ.get("PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
    base = Path(plugin_root).expanduser() if plugin_root else Path(__file__).resolve().parents[1]
    return (base / SKILL_RELATIVE_PATH).resolve()


def rubric_digest(skill_dir: Path) -> tuple[Path, str]:
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        raise GateError(f"找不到插件内置的审批依据 {skill_file}，无法按 write-chinese-tutorials 审查")
    active_files = [skill_file]
    references = skill_dir / "references"
    if references.is_dir():
        for current, dirnames, filenames in os.walk(references, topdown=True, followlinks=False):
            dirnames[:] = sorted(
                name for name in dirnames
                if name not in {".git", "__pycache__", ".DS_Store"}
            )
            for filename in sorted(filenames):
                if (
                    filename == ".DS_Store"
                    or filename.endswith(("~", ".bak", ".orig"))
                    or ".backup-" in filename
                ):
                    continue
                active_files.append(Path(current) / filename)
    digest = hashlib.sha256()
    try:
        for path in sorted(active_files, key=lambda item: item.relative_to(skill_dir).as_posix()):
            relative = path.relative_to(skill_dir).as_posix()
            digest.update(relative.encode("utf-8"))
            digest.update(b"\0")
            if path.is_symlink():
                digest.update(b"L")
                digest.update(os.readlink(path).encode("utf-8", errors="surrogateescape"))
            else:
                digest.update(b"F")
                with path.open("rb") as handle:
                    while chunk := handle.read(1024 * 1024):
                        digest.update(chunk)
            digest.update(b"\0")
    except OSError as exc:
        raise GateError(f"无法读取审批依据 {skill_file}：{exc}") from exc
    return skill_file, digest.hexdigest()


def diff_summary(root: Path) -> dict[str, Any]:
    executable = os.environ.get("DATAWHALE_REVIEW_GATE_WHALE", "whale")
    try:
        result = subprocess.run(
            [executable, "editor", "diff", "--json"],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": f"无法运行 whale editor diff --json：{exc}"}
    if result.returncode != 0:
        return {"error": f"whale editor diff --json 退出码 {result.returncode}"}
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return {"error": "whale editor diff --json 没有返回有效 JSON"}
    if not isinstance(data, dict):
        return {"error": "whale editor diff --json 没有返回对象"}
    documents: list[dict[str, Any]] = []
    for item in data.get("documents", [])[:MAX_DIFF_ITEMS]:
        if not isinstance(item, dict):
            continue
        documents.append({
            "path": str(item.get("path", ""))[:300],
            "ops": item.get("ops", {}),
            "deleted": item.get("deleted", 0),
        })
    created: list[str] = []
    for item in data.get("created", [])[:MAX_DIFF_ITEMS]:
        if isinstance(item, str):
            created.append(item[:300])
        elif isinstance(item, dict):
            created.append(str(item.get("path", item.get("name", "")))[:300])
    return {
        "documents": documents,
        "created": created,
        "images": data.get("images", {}),
        "problems": data.get("problems", []),
        "warnings": data.get("warnings", []),
        "inflight": bool(data.get("inflight", False)),
    }


def format_diff(summary: dict[str, Any]) -> list[str]:
    if summary.get("error"):
        return [f"- 自动读取失败：{summary['error']}。代理仍须运行 whale editor diff 并展示结果。"]
    lines: list[str] = []
    documents = summary.get("documents", [])
    created = summary.get("created", [])
    if not documents and not created:
        lines.append("- whale editor diff 未列出待提交的文档改动。")
    for item in documents:
        ops = item.get("ops") if isinstance(item.get("ops"), dict) else {}
        counts = "，".join(f"{key} {value}" for key, value in ops.items()) or "无操作计数"
        suffix = f"，删除 {item.get('deleted', 0)}" if item.get("deleted") else ""
        lines.append(f"- 修改：{item.get('path', '')}（{counts}{suffix}）")
    for path in created:
        lines.append(f"- 新建：{path}")
    if len(documents) >= MAX_DIFF_ITEMS or len(created) >= MAX_DIFF_ITEMS:
        lines.append(f"- 列表已截断，完整差异仍由代理逐项展示。")
    images = summary.get("images") if isinstance(summary.get("images"), dict) else {}
    if images:
        image_text = "，".join(f"{key} {value}" for key, value in images.items())
        lines.append(f"- 图片：{image_text}")
    if summary.get("problems"):
        lines.append(f"- 问题：{summary['problems']}")
    if summary.get("warnings"):
        lines.append(f"- 警告：{summary['warnings']}")
    if summary.get("inflight"):
        lines.append("- 警告：whale 报告有提交仍在处理。")
    return lines


def command_digest(command: str) -> str:
    return hashlib.sha256(command.strip().encode("utf-8")).hexdigest()


def approval_file(root: Path, session: str) -> Path:
    return root / "approvals" / f"{session_key(session)}.json"


def pending_file(root: Path, session: str) -> Path:
    return root / "pending" / f"{session_key(session)}.json"


def consume_valid_approval(
    root: Path,
    session: str,
    course: Path,
    digest: str,
    kind: str,
    rubric_path: Path,
    rubric_sha256: str,
    command_sha256: str,
) -> bool:
    path = approval_file(root, session)
    data = read_json(path)
    if data is None:
        return False
    now = int(time.time())
    matches = (
        data.get("session") == session_key(session)
        and data.get("course_root") == str(course)
        and data.get("digest") == digest
        and data.get("kind") == kind
        and data.get("rubric_path") == str(rubric_path)
        and data.get("rubric_digest") == rubric_sha256
        and data.get("command_digest") == command_sha256
        and int(data.get("expires_at", 0)) > now
    )
    with contextlib.suppress(FileNotFoundError):
        path.unlink()
    if matches:
        with contextlib.suppress(FileNotFoundError):
            pending_file(root, session).unlink()
    return matches


def deny_pre_tool(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=False))


def allow_silently() -> None:
    # Exiting without a blocking decision lets Codex execute the approved tool call.
    return None


def handle_pre_tool(payload: dict[str, Any]) -> Any:
    command = command_from_payload(payload)
    if not command:
        return allow_silently()
    guarded, actions, composite = find_guard_action(command)
    if guarded is None:
        return allow_silently()
    if guarded.get("help") or (guarded.get("kind") == "push" and guarded.get("dry_run")):
        return allow_silently()
    if guarded.get("kind") == "unknown":
        return deny_pre_tool(
            "Datawhale 审查门禁无法确认这条命令是否只执行一次 whale 提交。"
            "请直接把 `whale editor push -m ...` 作为单独的 Bash 命令运行，不要用 shell 包装或间接执行。"
        )
    if len(actions) != 1 or composite:
        return deny_pre_tool(
            "Datawhale 审查门禁拒绝复合或间接命令。一次批准只对应一个提交动作；"
            "请直接用单独的命令运行 `whale editor push -m ...` 或 `whale editor changes undo ...`，"
            "不要串接 `cd`、管道、重定向、子 shell 或第二条命令。"
        )

    session = str(payload.get("session_id") or "")
    course = target_course_root(payload, guarded)
    digest = course_digest(course)
    short = digest[:12]
    rubric_path, rubric_sha256 = rubric_digest(rubric_skill_dir())
    rubric_short = rubric_sha256[:12]
    command_sha256 = command_digest(command)
    kind = guarded["kind"]
    root = state_root()

    with state_lock(root):
        if consume_valid_approval(
            root, session, course, digest, kind, rubric_path, rubric_sha256, command_sha256
        ):
            append_audit(root, {
                "event": "pre_tool_use",
                "decision": "allowed_after_user_approval",
                "kind": kind,
                "course_root": str(course),
                "digest": digest,
                "rubric_path": str(rubric_path),
                "rubric_digest": rubric_sha256,
                "command_digest": command_sha256,
            })
            return allow_silently()

        summary = diff_summary(course)
        now = int(time.time())
        pending = {
            "session": session_key(session),
            "course_root": str(course),
            "digest": digest,
            "short": short,
            "rubric_path": str(rubric_path),
            "rubric_digest": rubric_sha256,
            "rubric_short": rubric_short,
            "command_digest": command_sha256,
            "kind": kind,
            "created_at": now,
            "expires_at": now + PENDING_TTL_SECONDS,
            "diff": summary,
        }
        write_json(pending_file(root, session), pending)
        append_audit(root, {
            "event": "pre_tool_use",
            "decision": "denied_needs_review",
            "kind": kind,
            "course_root": str(course),
            "digest": digest,
            "rubric_path": str(rubric_path),
            "rubric_digest": rubric_sha256,
            "command_digest": command_sha256,
        })
        phrase = f"批准发布 {short}" if kind == "push" else f"批准撤销 {short}"
        action_name = "whale editor push" if kind == "push" else "whale editor changes undo"
        lines = [
            f"Datawhale 审查门禁已拦截 `{action_name}`：当前内容还没有得到你的明确批准。",
            f"课程目录：{course}",
            f"内容摘要：{short}（完整摘要用于绑定本地内容）",
            "待审改动：",
            *format_diff(summary),
            "审查依据：",
            f"- {rubric_path}（版本摘要 {rubric_short}，包含 SKILL.md 和 references 下的活动文件）",
            "- 本门禁直接使用插件内置的 write-chinese-tutorials skill，不依赖外部副本。",
            "- 在 Codex 中调用名为 `$datawhale-review-gate:write-chinese-tutorials`。",
            "审查要求：",
            "1. 代理必须先调用 `$datawhale-review-gate:write-chinese-tutorials`，或直接阅读路径下列出的插件内置 skill，再审查本次课程改动。不要改用用户目录中的同名 skill。",
            "2. 向用户展示真实 diff、实际运行过的验证命令和结果；未验证项必须明确写“未验证”，禁止伪造结果、截图或运行记录。",
            "3. 用户核对上面的内容摘要和审查依据版本。任何课程文件或插件内置 write-chinese-tutorials skill 改动都会使本次摘要和后续批准失效。",
            "4. 批准还会绑定刚才被拦下的具体命令。批准后只能原样重试这条命令，修改参数或写成另一条命令都不会放行。",
            f"用户同意后，只回复这一行：{phrase}",
            "插件不会替用户输入批准，也不会把代理自己写的批准文字当成用户确认。",
        ]
        return deny_pre_tool("\n".join(lines))


def handle_user_prompt(payload: dict[str, Any]) -> Any:
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        return allow_silently()
    match = APPROVAL_RE.match(prompt)
    if match is None:
        return allow_silently()

    label, short = match.groups()
    expected_kind = "push" if label == "批准发布" else "undo"
    session = str(payload.get("session_id") or "")
    root = state_root()

    with state_lock(root):
        pending_path = pending_file(root, session)
        pending = read_json(pending_path)
        now = int(time.time())
        if pending is None:
            append_audit(root, {"event": "user_prompt", "decision": "invalid_no_pending", "kind": expected_kind})
            return {
                "decision": "block",
                "reason": "没有待审查的 Datawhale 提交请求，这条批准没有生效。"
            }
        course = Path(str(pending.get("course_root", "")))
        if not course.is_dir():
            pending_path.unlink(missing_ok=True)
            return {"decision": "block", "reason": "待审课程目录已不存在，这条批准没有生效。"}
        current_digest = course_digest(course)
        rubric_path, rubric_sha256 = rubric_digest(rubric_skill_dir())
        pending_valid = (
            pending.get("session") == session_key(session)
            and pending.get("kind") == expected_kind
            and pending.get("short") == short
            and pending.get("digest") == current_digest
            and pending.get("rubric_path") == str(rubric_path)
            and pending.get("rubric_digest") == rubric_sha256
            and isinstance(pending.get("command_digest"), str)
            and len(pending.get("command_digest")) == 64
            and int(pending.get("expires_at", 0)) > now
        )
        if not pending_valid:
            pending_path.unlink(missing_ok=True)
            append_audit(root, {
                "event": "user_prompt",
                "decision": "invalid_stale_or_wrong_digest",
                "kind": expected_kind,
                "course_root": str(course),
                "digest": current_digest,
                "rubric_path": str(rubric_path),
                "rubric_digest": rubric_sha256,
            })
            return {
                "decision": "block",
                "reason": "这条批准对应的摘要已失效、已过期或与当前操作不符，没有生效。代理必须先用新的内容摘要重新请求审查。"
            }

        approval = {
            "session": session_key(session),
            "course_root": str(course),
            "digest": current_digest,
            "kind": expected_kind,
            "rubric_path": str(rubric_path),
            "rubric_digest": rubric_sha256,
            "rubric_short": rubric_sha256[:12],
            "command_digest": pending["command_digest"],
            "created_at": now,
            "expires_at": now + APPROVAL_TTL_SECONDS,
        }
        write_json(approval_file(root, session), approval)
        pending_path.unlink(missing_ok=True)
        append_audit(root, {
            "event": "user_prompt",
            "decision": "approved",
            "kind": expected_kind,
            "course_root": str(course),
            "digest": current_digest,
            "rubric_path": str(rubric_path),
            "rubric_digest": rubric_sha256,
            "command_digest": pending["command_digest"],
        })
        return {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": (
                    f"用户已明确按插件内置的 write-chinese-tutorials {rubric_sha256[:12]} 批准课程内容摘要 {short} 对应的一次性 Datawhale {expected_kind} 操作。"
                    "请立即原样重试一次刚才被拦截的那条命令；不要修改参数或文件。批准使用一次后即失效。"
                ),
            }
        }


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        payload = hook_input()
        if mode == "pre-tool-use":
            output = handle_pre_tool(payload)
        elif mode == "user-prompt":
            output = handle_user_prompt(payload)
        else:
            raise GateError(f"未知的 hook 模式：{mode}")
        if output:
            print(json.dumps(output, ensure_ascii=False))
        return 0
    except BaseException as exc:
        message = str(exc).replace("\n", " ")[:500]
        if mode == "pre-tool-use":
            deny_pre_tool(f"Datawhale 审查门禁出错，已按失败关闭策略拒绝本次提交：{message}")
        elif mode == "user-prompt":
            print(json.dumps({
                "decision": "block",
                "reason": f"Datawhale 审查门禁出错，批准没有生效：{message}",
            }, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
