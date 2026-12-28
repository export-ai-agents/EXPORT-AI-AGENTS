"""Conservative deletion check for common shell commands, not a sandbox."""
import json
import os
from pathlib import Path
import re
import sys

MESSAGE = "Deletion blocked. Move items to {{QUARANTINE_DIR}} with ai-rules/tools/to_delete.py <path> --why <reason>. Only the person deletes, also in that folder."
DELETE = re.compile(
    r"""(?:^|[\s;&|(\x60'"/\\])(?:remove-item|rm|ri|del|erase|rmdir|rd|unlink|shred)(?:\.exe)?(?=[\s'"]|$)""",
    re.I,
)
UNSAFE = re.compile(
    r"\[(?:system\.)?io\.(?:file|directory)\]::delete|\.(?:remove|unlink|rmdir|rmtree|rmSync|rmdirSync|unlinkSync)\s*\(|\bfs(?:/promises)?(?:\\?['\"`]\s*\))?(?:\.promises|Promises)?\.rm\s*\("
    # Mirror copies and rimraf delete as well.
    r"|(?:^|[\n;|&({]|\s-c(?:ommand)?\s+[\x22']?)\s*clear-recyclebin\b(?![^\n;|]*\s-whatif\b)"
    r"|\brobocopy(?:\.exe)?\b[^\n;|]*\s/(?:mir|purge)\b|\brsync\b[^\n;|]*\s--del(?:ete\S*)?(?=\s|$)"
    r"|(?:^|[\n;|&(]|\b(?:npx|bunx|pnpx|(?:npm|pnpm|yarn|bun)(?:[ \t]+(?:run|x|exec|dlx|workspace[ \t]+\S+))?|exec|dlx|sudo|xargs)(?:[ \t]+-\S+(?:[ \t]+(?!rimraf\b)[^\s-]\S*)?){0,40})[ \t]*rimraf(?:@\S+)?[ \t]+\S"
    r"|\b(?:npx|bunx|pnpx|yarn|exec|dlx)(?:[ \t]+-\S+){41}", re.I  # nobody writes so many flags: past the limit deny, do not let through
)
NET_DELETE = re.compile(r"\.Delete\(\s*(?:\)|\$)")  # only this case: .delete() of other languages is not about files
FIND = re.compile(r"\bfind\b", re.I)
FIND_DELETE = re.compile(r"\s-delete\b", re.I)


def find_delete(command):
    for line in command.split("\n"):
        found = FIND.search(line)
        if found and FIND_DELETE.search(line, found.end()):
            return True
    return False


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


# Forgetting a file in Git and showing help delete nothing. After "--" every word is a file name.
# A backslash before a space or a quote makes them part of the name: "a\\ --cached" is one file.
WORD = r"""(?:"(?:[^"`$\n\\]|\\(?!["\n]))*"|'[^'\n]*'|[^\s;|&#()"'`$<>\\]|\\(?=[^\s"']))+"""
HARMLESS = re.compile(
    rf"""\bgit(?:[ \t]+-C[ \t]+{WORD})?[ \t]+rm(?=(?:[ \t]+(?!["'-]+[ \t]){WORD}){{0,40}}?[ \t]+--cached(?:[\s;|&]|$))"""
    r"""|(?<![\w/\\.-])rm(?=[ \t]+--help[ \t]*(?:$|[\n;|&>]|\d>))""")
# The rest of the same command. A variable or braces there may turn into --no-cached.
REST = re.compile(r"""(?s)(?:[<>]&|&>|"(?:[^"\\]|\\.)*"|'[^']*'|\\.|[^;|&\n"'\\])*""")
MAX_HARMLESS = 50


def forgets(match):
    if not match[0].startswith("git"):
        return "harmless"
    rest = REST.match(match.string, match.end())
    unclosed = match.string[rest.end():rest.end() + 1] in ("'", '"')
    return match[0] if unclosed or re.search(r"[${\x60]", rest[0]) else "harmless"


QUIET = re.compile(r"(?i)(?<=\s)(?:[012*]?>>?[ \t]*(?:/dev/null|\$null|nul)|[12]>&[12])(?=[\s;&|]|$)")
# The body of a Python file written with cat: "del x" is Python there, unless the line starts programs.
PYTHON_FILE = re.compile(
    r"""(?m)^[ \t]*(?:cd[ \t]+[\w./:~-]+[ \t]*&&[ \t]*)?cat[ \t]*>>?[ \t]*(?:"[^"`(\n]+\.py"|[\w./:~-]+\.py)[ \t]*"""
    r"""<<[ \t]*(['"])(\w+)\1[ \t]*$""")
CALLS = re.compile(r"(?i)system|popen|subprocess|run|call|exec|spawn")
PYTHON_WORD = re.compile(r"(?i)(?<![\w./\\-])(?:del|erase|rd|ri)(?=\s)")


def without_python(command):
    if "<#" in command:  # a PowerShell comment can hide the opening line
        return command
    lines = command.split("\n")
    index = 0
    while index < len(lines):
        opening = PYTHON_FILE.match(lines[index]) if "<<" in lines[index] else None
        if opening and opening[2] in lines[index + 1:]:
            end = lines.index(opening[2], index + 1)
            body = "\n".join(lines[index + 1:end])
            if not CALLS.search(body):
                lines[index + 1:end] = PYTHON_WORD.sub("python", body).split("\n")
            index = end
        index += 1
    return "\n".join(lines)


SEPARATOR = re.compile(r"(&&|\|\||[;&|()\n])")
TEXT = re.compile(r"(?i)\s*(?:echo|printf|write-output|write-host|git\s+commit)(?=\s)")
START = re.compile(r"(?i)\s*(remove-item|rm|ri|del|erase|rmdir|rd|unlink|shred)(?:\.exe)?(?=\s|$)")
MEMORY = re.compile(r"(?i)(?:env|function|variable|alias):[\w-]+")
ON_ERROR = re.compile(r"(?i)(?<=\s)-(?:erroraction|ea)[ \t]+(?:silentlycontinue|ignore|stop|continue)(?=\s|$)")
# After a link or a move an allowed path may hold someone's only copy.
MOVES = re.compile(r"(?i)\b(?:ln|mklink|junction|symboliclink|hardlink|mount|subst|mv|move|mi|ren|rni|rename\S*|robocopy|rsync)\b|\s-it\w*[\s:]+[jsh]|(?:^|\s)#")
MAX_PARTS = 200


def powershell_only(tail):
    """Remove-Item that shows what it would do, or clears the memory of the session, not the disk."""
    if re.search(r"""(?i)[{}`#"'<>]|(?:^|\s)--|,\s*$|,\s*-|-whatif\s*,""", tail):
        return False
    words = tail.replace(",", " ").split()
    if "-whatif" in (word.lower() for word in words):
        return True
    names = [word for word in words if word.lower() != "-force"]
    return bool(names) and all(MEMORY.fullmatch(word) for word in names)


TOKEN = re.compile(r"""("[^"]*"|'[^']*'|[^\s'"]+)""")
OPTIONS = {"-literalpath", "-path", "-force", "-recurse", "-confirm:$false", "--recursive", "--force"}


def under_allowed_root(target):
    # Check complete path components, never a substring elsewhere in the command.
    if any(c in target for c in "$%~*?[]{}!<>\x60,=^"):
        return False
    # Bash drops a backslash before a sign: \\.\\. is a way up. A colon belongs to the drive letter only.
    if re.search(r"\\(?![\w\\-])", target) or os.name == "nt" and ":" in target[2:]:
        return False
    if os.name != "nt" and "\\" in target:
        return False
    normalized = target.replace("\\", "/") if os.name == "nt" else target
    if ".." in normalized.split("/") or normalized.startswith("//"):
        return False
    roots = []  # the folder "to delete" is not an exception: only the person empties it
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


def safe_targets(tail, windows_flags, absolute):
    if tail.startswith(("'", '"')):
        tail = tail[1:]
    targets = []
    options = True
    for token in TOKEN.findall(tail):
        if options and token == "--":
            options = False
            continue
        if options and (token.lower() in OPTIONS or re.fullmatch(r"-[rfivdRF]+", token)
                        or windows_flags and re.fullmatch(r"(?i)/[sqf]", token)):
            continue
        targets.append(token.strip("'"+chr(34)))
    try:
        return bool(targets) and all(under_allowed_root(t) and (not absolute or Path(t).is_absolute()) for t in targets)
    except (OSError, RuntimeError, ValueError):
        return False


def check_command(command):
    reason = check_view(re.sub(r"[\\\x60]\r?\n", "", command))
    # For PowerShell a backslash at the end of a line is a path, and the next line is another command.
    if not reason and re.search(r"\\\r?\n", command):
        reason = check_view(re.sub(r"\x60\r?\n", "", command))
    return reason


def check_view(command):
    if (UNSAFE.search(command) or NET_DELETE.search(command) or find_delete(command)
            or attached_delete(command) or git_clean(command)):
        return MESSAGE
    command = without_python(command.replace("\r\n", "\n"))
    if "no-c" not in re.sub(r"""["'\\]""", "", command).lower() and len(HARMLESS.findall(command)) <= MAX_HARMLESS:  # git rm --cached --no-cached deletes the file
        command = HARMLESS.sub(forgets, command)
    command = QUIET.sub(" ", command)
    if not DELETE.search(command):
        return None
    if "\r" in command:  # shells disagree about a lone carriage return
        return MESSAGE
    # Split at every separator, even a quoted one: a part torn out of quotes is refused below.
    pieces = SEPARATOR.split(command)
    parts = []  # text, separators before it, separators after it
    before = []
    for index in range(0, len(pieces), 2):
        if pieces[index].strip():
            parts.append([pieces[index], before, []])
            before = []
        if index + 1 < len(pieces):
            before.append(pieces[index + 1])
            if parts:
                parts[-1][2].append(pieces[index + 1])
    several = len(parts) > 1 or any(sep != "\n" for sep in pieces[1::2])
    # Text stays text only when nothing can pass it on to a shell.
    only_shown = not re.search(r"[<>\x60$]|\s-[iopv]", command, re.I) and "|" not in pieces[1::2]
    if len(parts) > MAX_PARTS:
        return MESSAGE
    unsure = several and MOVES.search(command)
    steps = {";", "&&", "||", "\n"}
    for part, left, right in parts:
        match = DELETE.search(part)
        if not match:
            continue
        # Both kinds of quotes: one may be a plain character inside the other, counting proves nothing.
        if part.count('"') % 2 or part.count("'") % 2 or '"' in part and "'" in part or re.search(r"""[\\\x60]["']""", part):
            return MESSAGE
        if only_shown and TEXT.match(part) and "(" not in right:
            continue
        start = START.match(part)
        verb = start[1].lower() if start else ""
        tail = part[start.end():] if start else part[match.end():]
        if verb == "remove-item":
            tail = ON_ERROR.sub(" ", tail)
            if "(" not in right and powershell_only(tail):
                continue
        if several and (unsure or not start or not steps.issuperset(left + right)):
            return MESSAGE
        if not safe_targets(tail, verb in ("del", "erase", "rd"), several):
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
