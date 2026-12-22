"""Conservative deletion check for common shell commands, not a sandbox."""
import json
import os
from pathlib import Path
import re
import sys

MESSAGE = "Deletion blocked. Move items to {{QUARANTINE_DIR}} (AI_RULES_QUARANTINE_DIR) and log the move."
DELETE = re.compile(
    r"""(?:^|[\s;&|(\x60'"/\\])(?:remove-item|rm|ri|del|erase|rmdir|rd|unlink|shred)(?:\.exe)?(?=[\s'"]|$)""",
    re.I,
)
UNSAFE = re.compile(
    r"\[(?:system\.)?io\.(?:file|directory)\]::delete|\.(?:remove|unlink|rmdir|rmtree|rmSync|unlinkSync)\s*\("
    r"|\bfind\b[^\n]*\s-delete\b", re.I
)
# Attached cmd switches are only meaningful on command names, not path components.
ATTACHED = re.compile(
    r"""(?:^|[\s;&|(\x60'"])@?(?:del|erase|rmdir|rd)(?:\.exe)?"""
    r"""(?=/(?:[fpqs]|a(?::?[-a-z]*)?)(?:/|[\s'"]|$))""", re.I
)


def attached_delete(command):
    for segment in re.split(r"[;&|()\r\n]", command):
        # Literal arguments to these display commands are not command names.
        if re.match(r"^\s*@?(?:echo|type)(?:\s|$)", segment, re.I):
            continue
        if ATTACHED.search(segment):
            return True
    return False


GIT = re.compile(r"""(?:^|[\s;&|(\x60'"/\\])git(?:\.exe)?['"]?(?=\s)""", re.I)
GIT_ARG = re.compile(r"""(?:[^\s;&|()'"]+|"[^"]*"|'[^']*')+|[;&|()\n]""")
GIT_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace",
              "--config-env", "--super-prefix"}


def git_clean(command):
    for match in GIT.finditer(command):
        args = GIT_ARG.finditer(command, match.end())
        for token in args:
            arg = token.group().strip("'\"")
            if arg in GIT_VALUES:
                next(args, None)
            elif arg == "--":
                following = next(args, None)
                if following and following.group().strip("'\"").lower() == "clean":
                    return True
                break
            elif not arg.startswith("-"):
                if arg.lower() == "clean":
                    return True
                break
    return False


TOKEN = re.compile(r"""("[^"]*"|'[^']*'|[^\s'"]+)""")
OPTIONS = {"-literalpath", "-path", "-force", "-recurse", "-confirm:$false", "--recursive", "--force"}


def under_allowed_root(target):
    # Check complete path components, never a substring elsewhere in the command.
    if any(c in target for c in "$%~*?[]{}!<>\x60,"):
        return False
    if os.name != "nt" and "\\" in target:
        return False
    normalized = target.replace("\\", "/") if os.name == "nt" else target
    if ".." in normalized.split("/") or normalized.startswith("//"):
        return False
    roots = [os.environ.get("AI_RULES_QUARANTINE_DIR", "QUARANTINE")]
    # A checkout itself may live under the system temp directory.
    # Never implicitly exempt all relative paths in such a checkout.
    if Path(normalized).is_absolute():
        roots.extend(os.environ.get(key) for key in ("TMPDIR", "TEMP", "TMP"))
        if os.name != "nt":
            roots.extend(("/tmp", "/var/tmp"))
    path = Path(normalized).resolve()
    for value in roots:
        if not value:
            continue
        root = Path(value).resolve()
        if root != root.parent and root in path.parents:
            return True
    return False


def check_command(command):
    command = re.sub(r"[\\\x60]\r?\n", "", command)
    if UNSAFE.search(command) or attached_delete(command) or git_clean(command):
        return MESSAGE
    if DELETE.search(command) and re.search(r"[;&|()\n]", command):
        # Ambiguous shell syntax cannot qualify for a path exemption.
        return MESSAGE
    for part in re.split(r"[;&|()\n]", command):
        match = DELETE.search(part)
        if not match:
            continue
        tail = part[match.end():]
        if tail.startswith(("'", '"')):
            tail = tail[1:]
        targets = []
        options = True
        for token in TOKEN.findall(tail):
            if options and token == "--":
                options = False
                continue
            if options and (token.lower() in OPTIONS or re.fullmatch(r"-[rfivdRF]+", token)):
                continue
            targets.append(token.strip("'"+chr(34)))
        try:
            safe = targets and all(under_allowed_root(t) for t in targets)
        except (OSError, RuntimeError, ValueError):
            safe = False
        if not safe:
            return MESSAGE
    return None


def reject_constant(_):
    raise ValueError("Invalid JSON number")


def main():
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
        if not raw.strip():
            return 0
        data = json.loads(raw, parse_constant=reject_constant)
        if not isinstance(data, dict):
            raise ValueError("Expected an object")
    except (ValueError, RecursionError):
        print("Invalid JSON input: expected a UTF-8 tool event object.", file=sys.stderr)
        return 2
    call = data.get("toolCall")
    agy = isinstance(call, dict)
    fields = call.get("args") if agy else data.get("tool_input")
    reason = None
    if isinstance(fields, dict):
        for key in ("command", "cmd", "CommandLine"):
            command = fields.get(key)
            if isinstance(command, list):
                command = " ".join(map(str, command))
            if isinstance(command, str):
                reason = check_command(command)
                if reason:
                    break
    if agy:
        output = {"decision": "deny", "reason": reason} if reason else {}
    elif not reason:
        return 0
    elif data.get("hook_event_name") == "PreToolUse":
        output = {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}
    else:
        sys.stderr.reconfigure(encoding="utf-8")
        print(reason, file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
