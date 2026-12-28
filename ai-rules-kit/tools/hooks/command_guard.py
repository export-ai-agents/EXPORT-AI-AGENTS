"""PreToolUse — запрет встроенного кода Python, принудительного git push и закрытия программ по имени."""
import json
import re
import sys


PYTHON_REASON = "Запуск Python через -c или - запрещён. Запиши код в файл .py и запусти этот файл."
GIT_REASON = "Принудительный git push запрещён. Не переписывай историю без явного согласия пользователя."
PROCESS_REASON = ("Закрывать программы по имени нельзя: закроются и чужие окна с тем же именем. "
                  "Найди номер своего процесса и закрой его по номеру (-Id, /PID).")

# Не разбиваем пути Windows по обратной косой черте и команды по знакам в кавычках.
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
            return False  # Далее идут аргументы файла или модуля.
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
                return "Превышена глубина проверки вложенных команд."
            return check_command(" ".join(args), depth + 1)
    return None


WRAPPERS = {"sudo", "nohup", "command", "exec", "call", "time", "timeout", "env", "xargs", "if", "then", "do", "else"}


def command_name(words):
    """Имя программы в начале команды и её аргументы строчными буквами."""
    words = [str(word).lower() for word in words]
    while words and words[0] in WRAPPERS:
        if words[:2] == ["command", "-v"]:  # command -v только ищет программу
            return "", []
        words = words[1:]
        while words and re.fullmatch(r"-.*|\d+[smhd]?|\w+=.*", words[0]):  # ключи и время обёртки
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


def check_words(words, depth=0):
    words = list(words)
    if closes_by_name(words):
        return PROCESS_REASON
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
    by_name = False  # слева в этом же конвейере — Get-Process без номера
    end = -1
    command = re.sub(r"[\\`]\r?\n", "", command)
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
                by_name = False  # конвейер кончился: другой знак или «||»
            words = []
        else:
            part = token[1:-1] if token[0] in "'\"" else token
            if token.startswith('"'):
                part = re.sub(r'[\\\x60]"', '"', part)
            if words and match.start() == end:
                words[-1] += part  # Например, git -c user.name="A B" push -f.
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
    if isinstance(fields, dict):
        for key in ("command", "cmd", "CommandLine"):
            command = fields.get(key)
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
