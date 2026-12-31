"""PreToolUse — stops inline Python code, a forced git push, closing programs by name, closing tabs of Orca where work is going on, a helper in the main copy."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


PYTHON_REASON = "Running Python with -c or - is not allowed. Write the code to a .py file and run that file."
GIT_REASON = "A forced git push is not allowed. Do not rewrite history without the clear consent of the person."
PROCESS_REASON = ("Do not close programs by name: other windows with the same name would close too. "
                  "Find the number of your own process and close it by the number (-Id, /PID).")
TAB_REASON = ("Do not close tabs of Orca by command: work may be going on in them. The person closes a tab by hand or writes /clpages.")
HELPER_REASON = "Only the main chat may run /clpages, and only when the person wrote it. A helper agent may not."
ORCA_LOOK = Path(__file__).resolve().parents[2] / "modules" / "orca-look" / "orca_look.py"
COPY_HINT = f'A helper gets a copy of its own: python -I "{ORCA_LOOK.as_posix()}" task "<project>" <number> --agent <agent> --prompt "<text>".'
MAIN_REASON = "This is the main copy of a project, only the chat that leads works there. " + COPY_HINT
PLACE_REASON = 'It cannot be checked where this agent would work. Name the full path of a copy: --worktree "path:<full path>". ' + COPY_HINT

# Windows paths are not split at a backslash, nor commands at signs inside quotes.
TOKEN = re.compile(r""""(?:\\.|\x60.|[^"\\\x60])*"|'[^']*'|[;&|()\n]|[^\s;&|()'"]+|['"]""")
MAX_DEPTH = 3
SHELLS = {"bash", "sh", "dash", "zsh", "cmd", "powershell", "pwsh"}
PYTHON = re.compile(r"(?:python(?:3(?:\.\d+)?)?|py)(?:\.exe)?", re.I)
GIT_VALUES = {"-C", "-c", "--git-dir", "--work-tree", "--namespace",
              "--config-env", "--super-prefix"}


def inline_python(args):
    for arg in args:
        if arg == "-" or arg.startswith("-c"):
            return True
        if arg == "--":
            return next(args, None) == "-"
        if not arg.startswith("-") or arg.startswith("-m") or arg in ("-V", "--version"):
            return False  # What follows are the arguments of the file or module.
        if arg in ("-X", "-W", "--check-hash-based-pycs"):
            next(args, None)
        elif re.match(r"^-[bBdEiIOPqRsSuvx]+c", arg):
            return True
    return False


def force_push(args):
    for arg in args:
        if arg in GIT_VALUES:
            next(args, None)
        elif not arg.startswith("-"):
            if arg != "push":
                return False
            break
    for arg in args:
        if arg in ("--force", "--force-with-lease") or arg.startswith("--force-with-lease="):
            return True
        if arg.startswith("+") or re.match(r"^-[vqnuda46]*f", arg):
            return True
    return False


def check_wrapper(shell, args, depth):
    for arg in args:
        flag = arg.lower()
        if shell == "cmd":
            execute = flag in ("/c", "/k")
        elif shell in ("powershell", "pwsh"):
            execute = flag in ("-command", "-c", "/command", "/c")
        else:
            execute = re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", arg)
        if execute:
            if depth >= MAX_DEPTH:
                return "The commands are nested too deeply to be checked."
            return check_command(" ".join(args), depth + 1)
    return None


WRAPPERS = {"sudo", "nohup", "command", "exec", "call", "time", "timeout", "env", "xargs", "if", "then", "do", "else"}


def command_name(words):
    """The name of the program at the start of a command and its arguments in small letters."""
    words = [str(word).lower() for word in words]
    if words and re.match(r"\$[\w:]+(?:=|$)", words[0]):  # PowerShell: $r = program, $r=program
        rest = words[0].partition("=")[2]
        if "=" in words[0]:
            words = [rest, *words[1:]] if rest else words[1:]
        elif words[1:2] and words[1].startswith("="):
            words = [words[1][1:], *words[2:]] if words[1] != "=" else words[2:]
    while words and re.fullmatch(r"\w+=.*", words[0], re.S):  # A=1 program
        words = words[1:]
    while words and words[0] in WRAPPERS:
        if words[:2] == ["command", "-v"]:  # command -v only looks for a program
            return "", []
        words = words[1:]
        while words and re.fullmatch(r"-.*|\d+[smhd]?|\w+=.*", words[0]):  # keys and time of the wrapper
            words = words[1:]
    return (words[0].replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".exe"), words[1:]) if words else ("", [])


def closes_by_name(words):
    name, args = command_name(words)
    if name in ("pkill", "killall"):
        return True
    if name == "taskkill":
        return any(re.fullmatch(r"[/-]{1,2}im", arg) or arg.startswith("imagename") for arg in args)
    if name == "kill":  # in Bash «kill -n 9 123» names a signal, not a program
        return any(re.match(r"-(?:name?|pr[a-z]*)(?::|$)", arg) for arg in args)
    return name in ("stop-process", "spps") and any(re.match(r"-(?:n(?:a(?:me?)?)?|pr[a-z]*)(?::|$)", arg) for arg in args)


# orca, orca.exe, a full path, $ORCA_CLI_COMMAND, ${ORCA_CLI_COMMAND:-orca}, $env:…, %…%, !…!
ORCA = re.compile(r"[$%!]?\{?(?:env:)?orca(?:[-_]\w+)*(?::?[-=?+][^}]*)?\}?[%!]?(?:\.(?:cmd|bat|ps1))?")


def verbs(args):
    """The two words that name a command of Orca. Keys may stand before them: orca --json terminal close."""
    found = []
    for n, arg in enumerate(args):
        value = n and args[n - 1].startswith("-") and "=" not in args[n - 1] and arg not in ("terminal", "worktree", "agent", "close", "rm", "launch")
        if not arg.startswith("-") and not value:
            found.append(arg)
    return found[:2]


def worktree_of(words):
    """The value of --worktree as it was written."""
    words = list(map(str, words))
    return next((w.partition("=")[2] or "".join(words[n + 1:n + 2]) for n, w in enumerate(words) if re.match(r"--worktree(?:=|$)", w, re.I)), "")


def launches_in_main(words):
    """Orca: an agent started in the main copy of a project. A copy for a task holds a file .git, the main one a folder."""
    name, args = command_name(words)
    if not ORCA.fullmatch(name) or "--help" in args or verbs(args) != ["agent", "launch"] or not ORCA_LOOK.is_file():
        return None
    found = re.fullmatch(r"(?:path:|id:.*?::)(.+)", worktree_of(words), re.I | re.S)
    path = found[1].strip() if found else ""
    if os.name == "nt":  # /c/projects of Git Bash
        path = re.sub(r"^/([a-z])(?:/|$)", r"\1:/", path, flags=re.I)
    try:
        if not path or not Path(path).is_absolute() or not Path(path).is_dir():
            return PLACE_REASON
        here = Path(path).resolve()
        mark = next((folder / ".git" for folder in (here, *here.parents) if (folder / ".git").exists()), None)
        return MAIN_REASON if mark and mark.is_dir() else None  # no Git: such a folder has no copies
    except (OSError, ValueError):
        return PLACE_REASON


def closes_tabs(words):
    """Orca: closing a terminal tab, removing a workspace where a protected tab is open."""
    name, args = command_name(words)
    if not ORCA.fullmatch(name) or "--help" in args:
        return None
    if verbs(args) == ["terminal", "close"]:
        return TAB_REASON
    if verbs(args) != ["worktree", "rm"] or not ORCA_LOOK.is_file():  # without the module nobody knows the state of the tabs
        return None
    try:
        done = subprocess.run([sys.executable, "-I", str(ORCA_LOOK), "may-remove", "--worktree=" + worktree_of(words)], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=20, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        why = done.stderr.strip()[-300:] if done.returncode else ""
    except (OSError, subprocess.TimeoutExpired):
        why = "Orca did not answer"
    return f"This workspace of Orca may not be removed now. {why}. The person closes the tab by hand." if why else None


def check_words(words, depth=0):
    words = list(words)
    if closes_by_name(words):
        return PROCESS_REASON
    reason = closes_tabs(words) or launches_in_main(words)
    if reason:
        return reason
    args = iter(words)
    for word in args:
        name = word.replace("\\", "/").rsplit("/", 1)[-1]
        if PYTHON.fullmatch(name):
            return PYTHON_REASON if inline_python(args) else None
        elif name.lower() in ("git", "git.exe"):
            return GIT_REASON if force_push(args) else None
        shell = name.lower().removesuffix(".exe")
        if shell in SHELLS:
            return check_wrapper(shell, args, depth)
    return None


def check_command(command, depth=0):
    words = []
    by_name = False  # on the left in the same pipeline: Get-Process without a number
    end = -1
    command = re.sub(r"[\\`]\r?\n", "", command)
    command = re.sub(r"=`([^\s`]*orca[^`]*)`", r"=\n\1\n", command, flags=re.I)  # Bash: r=`orca …`. Backquotes elsewhere are mostly text
    for match in TOKEN.finditer(command):
        token = match.group()
        if token in (";", "&", "|", "(", ")", "\n"):
            name, options = command_name(words)
            if by_name and name in ("stop-process", "spps", "kill"):
                return PROCESS_REASON
            reason = check_words(words, depth)
            if reason:
                return reason
            if name in ("get-process", "gps"):
                by_name = not any(arg.startswith("-id") for arg in options)
            if words and token != "|" or not words and token == "|" and command[match.start() - 1:match.start()] == "|":
                by_name = False  # the pipeline has ended: another sign or "||"
            words = []
        else:
            part = token[1:-1] if token[0] in "'\"" else token
            if token.startswith('"'):
                part = re.sub(r'[\\\x60]"', '"', part)
            if words and match.start() == end:
                words[-1] += part  # For example, git -c user.name="A B" push -f.
            else:
                words.append(part)
            end = match.end()
    if by_name and command_name(words)[0] in ("stop-process", "spps", "kill"):
        return PROCESS_REASON
    return check_words(words, depth)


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
    helper = data.get("agent_id") or data.get("rootConversationId") not in (None, "", data.get("conversationId"))
    if isinstance(fields, dict):
        for key in ("command", "cmd", "CommandLine"):
            command = fields.get(key)
            if helper and re.search(r"orca_look\.py\W+close-ready", " ".join(map(str, command)) if isinstance(command, list) else str(command or "")):
                reason = HELPER_REASON
                break
            if isinstance(command, list):
                reason = check_words(map(str, command))
                if not reason:
                    reason = check_command(" ".join(map(str, command)))
            elif isinstance(command, str):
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
