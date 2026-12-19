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

REVIEW_TTL_SECONDS = 30 * 60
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
RUBRIC_ENV = "DATAWHALE_REVIEW_GATE_RUBRIC"
SKILL_RELATIVE_PATH = Path("skills") / "write-chinese-tutorials"
LIST_ITEM_RE = re.compile(r"^(?:[-*]|\d+\.)\s+(.+)$")
VALID_REVIEW_STATUSES = {"pass", "fixed", "not_applicable"}
GENERIC_EVIDENCE = {
    "ok", "pass", "passed", "done", "yes", "checked", "n/a", "na", "none", "-",
    "通过", "已检查", "已核对", "无", "无问题", "没有问题",
}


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
        raise GateError("当前平台不支持 fcntl 文件锁，无法安全记录逐项审查结果，拒绝提交")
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
        raise GateError("课程目录参数含有通配符，无法确认审查对应哪一门课程")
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
        raise GateError(f"找不到插件内置的审查依据 {skill_file}，无法按 write-chinese-tutorials 审查")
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
        raise GateError(f"无法读取审查依据 {skill_file}：{exc}") from exc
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


def _normalize_rule_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def skill_rules() -> list[dict[str, str]]:
    """Extract rule paragraphs and list items verbatim from the bundled skill."""
    skill_file = rubric_skill_dir() / "SKILL.md"
    try:
        lines = skill_file.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise GateError(f"无法读取插件内置写作 skill {skill_file}：{exc}") from exc

    if lines and lines[0].strip() == "---":
        try:
            frontmatter_end = lines.index("---", 1)
        except ValueError as exc:
            raise GateError(f"插件内置写作 skill 的 frontmatter 不完整：{skill_file}") from exc
        lines = lines[frontmatter_end + 1:]

    rules: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    h2 = ""
    h3 = ""
    skip_section = False
    in_code = False
    paragraph: list[str] = []

    def add_rule(raw_text: str) -> None:
        normalized = _normalize_rule_text(raw_text)
        if not normalized:
            return
        section = " / ".join(part for part in (h2, h3) if part)
        token = f"{section}\0{normalized}"
        source_id = hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]
        if source_id in seen_ids:
            raise GateError(f"插件内置写作 skill 出现重复原文条目：{source_id}")
        seen_ids.add(source_id)
        rules.append({
            "source_id": source_id,
            "section": section,
            "text": normalized,
        })

    def flush_paragraph() -> None:
        if paragraph:
            add_rule(" ".join(paragraph))
            paragraph.clear()

    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("```"):
            flush_paragraph()
            in_code = not in_code
            continue
        if in_code:
            continue
        if not stripped:
            flush_paragraph()
            continue
        heading = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            level, title = heading.groups()
            if level == "#":
                h2 = ""
                h3 = ""
                skip_section = False
            elif level == "##":
                h2 = title.strip()
                h3 = ""
                skip_section = ("历史案例索引" in h2) or ("提交前逐项确认" in h2)
            else:
                h3 = title.strip()
            continue
        if skip_section:
            continue
        if stripped.startswith(">") or stripped.startswith("|"):
            flush_paragraph()
            continue
        list_item = LIST_ITEM_RE.match(stripped)
        if list_item:
            flush_paragraph()
            add_rule(list_item.group(1))
            continue
        paragraph.append(stripped)

    flush_paragraph()
    if not rules:
        raise GateError(f"插件内置写作 skill {skill_file} 没有可核对的原文条目")
    return rules


def review_file(root: Path, session: str) -> Path:
    return root / "reviews" / f"{session_key(session)}.json"


def deny_pre_tool(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=False))


def allow_silently() -> Any:
    # Exiting without a blocking decision lets Codex execute the checked tool call.
    return None


def parse_review_submission(command: str, payload: dict[str, Any]) -> tuple[bool, Any]:
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError as exc:
        if "review_gate.py" in command and "submit-review" in command:
            raise GateError("submit-review 命令引号不完整，无法读取逐项结果") from exc
        return False, None
    if len(tokens) < 2 or Path(tokens[0]).name.lower() not in {"python", "python3"}:
        return False, None
    script = Path(tokens[1]).expanduser()
    if not script.is_absolute():
        script = workdir_from_payload(payload) / script
    try:
        script = script.resolve()
    except OSError:
        return False, None
    if script != Path(__file__).resolve():
        return False, None
    if len(tokens) < 3 or tokens[2] != "submit-review":
        return False, None
    if len(tokens) != 5 or tokens[3] != "--json":
        raise GateError(
            "逐项审查结果必须通过单独一条命令提交，格式为 "
            "`python3 <门禁脚本> submit-review --json '<JSON>'`"
        )
    if "$(" in command or "`" in command:
        raise GateError("submit-review 命令不能包含命令替换")
    try:
        parsed = json.loads(tokens[4])
    except ValueError as exc:
        raise GateError("submit-review 的 --json 内容不是有效 JSON") from exc
    if not isinstance(parsed, dict):
        raise GateError("submit-review 的 JSON 顶层必须是对象")
    return True, parsed


def validate_checks(payload: dict[str, Any], rule_items: list[dict[str, str]]) -> list[dict[str, str]]:
    raw_checks = payload.get("checks")
    if not isinstance(raw_checks, list):
        raise GateError('逐项结果必须提供 `{"checks": [...]}` 数组')
    expected = {item["source_id"]: item for item in rule_items}
    seen: set[str] = set()
    validated: list[dict[str, str]] = []
    for index, raw in enumerate(raw_checks, start=1):
        if not isinstance(raw, dict):
            raise GateError(f"checks 第 {index} 项不是对象")
        source_id = raw.get("source_id")
        if not isinstance(source_id, str) or source_id not in expected:
            raise GateError(f"checks 第 {index} 项使用了未知原文条目：{source_id!r}")
        if source_id in seen:
            raise GateError(f"原文条目 {source_id} 重复填写")
        seen.add(source_id)
        status = raw.get("status")
        if status not in VALID_REVIEW_STATUSES:
            raise GateError(
                f"原文条目 {source_id} 的 status 必须是 pass、fixed 或 not_applicable，实际为 {status!r}"
            )
        evidence = raw.get("evidence")
        if not isinstance(evidence, str):
            raise GateError(f"原文条目 {source_id} 必须填写 evidence 字符串")
        evidence = " ".join(evidence.split()).strip()
        normalized = evidence.strip("。.!！ ").lower()
        if len(evidence) < 4 or normalized in GENERIC_EVIDENCE:
            raise GateError(
                f"原文条目 {source_id} 的 evidence 太空泛。请写明核对的具体文件、段落、命令或实际观察。"
            )
        validated.append({
            "source_id": source_id,
            "section": expected[source_id]["section"],
            "text": expected[source_id]["text"],
            "status": status,
            "evidence": evidence,
        })
    missing = [item["source_id"] for item in rule_items if item["source_id"] not in seen]
    if missing:
        raise GateError("以下原文条目没有填写结果：" + "、".join(missing))
    if len(validated) != len(rule_items):
        raise GateError("原文条目数量与插件内置写作 skill 不一致")
    return validated


def review_summary(validated: list[dict[str, str]]) -> dict[str, Any]:
    canonical = json.dumps(validated, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "digest": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "items": {item["source_id"]: item["status"] for item in validated},
        "count": len(validated),
    }


def pending_matches(
    pending: dict[str, Any],
    session: str,
    course: Path,
    digest: str,
    kind: str,
    rubric_path: Path,
    rubric_sha256: str,
    command_sha256: str,
    now: int,
) -> bool:
    return (
        pending.get("session") == session_key(session)
        and pending.get("course_root") == str(course)
        and pending.get("digest") == digest
        and pending.get("kind") == kind
        and pending.get("rubric_path") == str(rubric_path)
        and pending.get("rubric_digest") == rubric_sha256
        and pending.get("command_digest") == command_sha256
        and int(pending.get("expires_at", 0)) > now
    )


def handle_review_submission(payload: dict[str, Any], review_payload: dict[str, Any]) -> Any:
    session = str(payload.get("session_id") or "")
    root = state_root()
    with state_lock(root):
        path = review_file(root, session)
        pending = read_json(path)
        now = int(time.time())
        if pending is None:
            append_audit(root, {
                "event": "review_submitted",
                "decision": "rejected_no_pending_review",
            })
            return deny_pre_tool(
                "Datawhale 审查门禁没有找到待审查的提交。先运行一次被拦下的 whale 提交命令，"
                "再按内置 skill 原文逐项检查。"
            )
        course = Path(str(pending.get("course_root", "")))
        if not course.is_dir():
            path.unlink(missing_ok=True)
            return deny_pre_tool("待审查的课程目录已不存在，逐项结果没有记录。")

        digest = course_digest(course)
        rubric_path, rubric_sha256 = rubric_digest(rubric_skill_dir())
        kind = str(pending.get("kind", ""))
        current_command_digest = str(pending.get("command_digest", ""))
        matches = pending_matches(
            pending,
            session,
            course,
            digest,
            kind,
            rubric_path,
            rubric_sha256,
            current_command_digest,
            now,
        )
        if not matches:
            path.unlink(missing_ok=True)
            append_audit(root, {
                "event": "review_submitted",
                "decision": "rejected_stale",
                "kind": kind,
                "course_root": str(course),
                "digest": digest,
                "rubric_path": str(rubric_path),
                "rubric_digest": rubric_sha256,
            })
            return deny_pre_tool(
                "课程内容、插件内置写作 skill 或待审命令已经变化。旧的逐项结果不能复用。"
                "请重新尝试刚才的 whale 提交命令，再从头逐项确认。"
            )

        try:
            validated = validate_checks(review_payload, skill_rules())
        except GateError as exc:
            append_audit(root, {
                "event": "review_submitted",
                "decision": "rejected_invalid",
                "kind": kind,
                "course_root": str(course),
                "digest": digest,
                "rubric_path": str(rubric_path),
                "rubric_digest": rubric_sha256,
                "command_digest": current_command_digest,
            })
            return deny_pre_tool(f"逐项审查结果未通过门禁检查：{exc}")

        summary = review_summary(validated)
        pending["review"] = {
            **summary,
            "submitted_at": now,
        }
        write_json(path, pending)
        append_audit(root, {
            "event": "review_submitted",
            "decision": "accepted",
            "kind": kind,
            "course_root": str(course),
            "digest": digest,
            "rubric_path": str(rubric_path),
            "rubric_digest": rubric_sha256,
            "command_digest": current_command_digest,
            "review_digest": summary["digest"],
            "item_count": summary["count"],
        })
        # Let the helper process finish. The next matching submission consumes the result.
        return allow_silently()


def review_reminder(rule_items: list[dict[str, str]]) -> list[str]:
    script = Path(__file__).resolve()
    first_id = rule_items[0]["source_id"] if rule_items else "a1b2c3d4e5f6"
    lines = [
        "以下条目逐字提取自插件内置的 SKILL.md。插件没有另写写作标准：",
        *[
            f"- `{item['source_id']}`｜{item['section']}｜{item['text']}"
            for item in rule_items
        ],
        "完成对实际文件、diff 和验证结果的检查后，运行下面这一条命令提交逐项结果：",
        f"python3 {script} submit-review --json '<JSON>'",
        f'JSON 格式：{{"checks":[{{"source_id":"{first_id}","status":"pass","evidence":"具体文件、段落或验证依据"}}]}}',
        "所有原文条目都必须出现一次。status 只能是 pass、fixed 或 not_applicable。"
        "evidence 不能为空或只写“已检查”“通过”。发现问题的项目须先修正，再记为 fixed 或 pass。",
        "门禁接受逐项结果后，原样重试刚才被拦下的 whale 命令。",
        "人工核对在 Datawhale 编辑器里进行。不要向用户索要聊天里的“批准”或“核对确认”。",
    ]
    return lines


def handle_pre_tool(payload: dict[str, Any]) -> Any:
    command = command_from_payload(payload)
    if not command:
        return allow_silently()

    try:
        recognized_submission, review_payload = parse_review_submission(command, payload)
    except GateError as exc:
        return deny_pre_tool(str(exc))
    if recognized_submission:
        return handle_review_submission(payload, review_payload)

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
            "Datawhale 审查门禁拒绝复合或间接命令。一次逐项审查只对应一个提交动作；"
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
    rule_items = skill_rules()
    root = state_root()

    with state_lock(root):
        path = review_file(root, session)
        pending = read_json(path)
        now = int(time.time())
        if pending is not None and pending_matches(
            pending,
            session,
            course,
            digest,
            kind,
            rubric_path,
            rubric_sha256,
            command_sha256,
            now,
        ):
            review = pending.get("review")
            review_valid = isinstance(review, dict)
            if review_valid:
                expected_ids = [item["source_id"] for item in rule_items]
                stored_items = review.get("items")
                review_valid = (
                    isinstance(stored_items, dict)
                    and set(stored_items) == set(expected_ids)
                    and len(stored_items) == len(expected_ids)
                    and all(status in VALID_REVIEW_STATUSES for status in stored_items.values())
                    and review.get("count") == len(rule_items)
                    and isinstance(review.get("digest"), str)
                    and len(review.get("digest", "")) == 64
                )
            if review_valid:
                path.unlink(missing_ok=True)
                append_audit(root, {
                    "event": "pre_tool_use",
                    "decision": "allowed_after_source_review",
                    "kind": kind,
                    "course_root": str(course),
                    "digest": digest,
                    "rubric_path": str(rubric_path),
                    "rubric_digest": rubric_sha256,
                    "command_digest": command_sha256,
                    "review_digest": review["digest"],
                    "item_count": review["count"],
                })
                return allow_silently()

        summary = diff_summary(course)
        pending_record = {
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
            "expires_at": now + REVIEW_TTL_SECONDS,
            "diff": summary,
        }
        write_json(path, pending_record)
        append_audit(root, {
            "event": "pre_tool_use",
            "decision": "denied_needs_source_review",
            "kind": kind,
            "course_root": str(course),
            "digest": digest,
            "rubric_path": str(rubric_path),
            "rubric_digest": rubric_sha256,
            "command_digest": command_sha256,
        })
        action_name = "whale editor push" if kind == "push" else "whale editor changes undo"
        lines = [
            f"Datawhale 审查门禁已拦截 `{action_name}`。先按插件内置写作 skill 逐项完成自检，不是在聊天里向用户索取批准。",
            f"课程目录：{course}",
            f"内容摘要：{short}",
            "待审改动：",
            *format_diff(summary),
            "审查依据：",
            f"- {rubric_path}（版本摘要 {rubric_short}，包含 SKILL.md 和 references 下的活动文件）",
            "- 在 Codex 中调用 `$datawhale-review-gate:write-chinese-tutorials`。",
            "- 不要改用用户目录中的同名 skill。",
            *review_reminder(rule_items),
            "课程内容、内置 skill 或命令任一变化后，已经记录的逐项结果都会失效。",
            "用户的人工核对会在 Datawhale 编辑器里查看提交后的修改。",
        ]
        return deny_pre_tool("\n".join(lines))


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "submit-review":
        print("Datawhale 审查门禁已处理 submit-review 请求。请原样重试刚才被拦下的命令。")
        return 0
    try:
        payload = hook_input()
        if mode == "pre-tool-use":
            output = handle_pre_tool(payload)
        else:
            raise GateError(f"未知的 hook 模式：{mode}")
        if output:
            print(json.dumps(output, ensure_ascii=False))
        return 0
    except BaseException as exc:
        message = str(exc).replace("\n", " ")[:500]
        if mode == "pre-tool-use":
            deny_pre_tool(f"Datawhale 审查门禁出错，已按失败关闭策略拒绝本次提交：{message}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
