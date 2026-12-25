"""Кто ведёт проект: один проект — один ведущий чат.

  python -I lead.py take <папка проекта> --next "<шаг>"    взять проект
  python -I lead.py update <папка проекта> --next "<шаг>"  записать следующий шаг
  python -I lead.py release <папка проекта>                освободить
  python -I lead.py show                                   кто что ведёт

Код 1 — проект ведёт другой чат или запись не прочитана: ничего не изменено.
Код 3 — программа не узнала чат: повтори с ключом --me <имя>.
Проект — это папка Git целиком, её копии (worktree) тоже. Без Git — та папка, которую указали.
take --separate — в одной большой папке лежит несколько проектов, и человек сказал, что этот отдельный. Программа это запомнит.
take --force — только когда человек прямо попросил этот чат вести проект.
Записи лежат рядом с правилами, в папке ai-rules-leads. В сеть программа не ходит.
"""
import argparse
import contextlib
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

# Orca first: its number stays the same when the chat inside is restarted.
CHAT_IDS = ("ORCA_AGENT_SESSION_ID", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")
QUIET_HOURS = 24


class Refused(Exception):
    """A plain message for the AI; nothing was changed."""
    code = 1


class Unknown(Refused):
    code = 3


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def store(value):
    if value:
        return Path(value)
    rules = Path(__file__).resolve().parents[1]
    if rules.name != "ai-rules":
        raise Refused("Набор не установлен: запусти программу из папки ai-rules/tools или укажи --dir.")
    return rules.parent / "ai-rules-leads"


def place(value):
    """(folder, top of its Git or None). A folder of a Git worktree becomes the same folder of the main copy."""
    start = Path(value).resolve()
    if not start.is_dir():
        raise Refused(f"Нет такой папки: {value}")
    top = next((d for d in (start, *start.parents) if (d / ".git").exists()), None)
    if top is None or top == Path.home().resolve():  # some people keep their settings in a Git of the home folder
        return start, None
    if (top / ".git").is_file():
        target = (top / (top / ".git").read_text(encoding="utf-8").partition("gitdir:")[2].strip()).resolve()
        if target.parent.name == "worktrees":
            common = target.parents[1]
            main = common.parent if common.name == ".git" else common  # a bare store has no main folder
            return main / start.relative_to(top), main
    return start, top


def file_for(folder, project):
    name = re.sub(r"[^\w-]+", "-", project.name).strip("-") or "root"
    key = os.path.normcase(project)
    if sys.platform == "darwin":  # its disks do not tell capital letters from small ones
        key = key.casefold()
    code = hashlib.sha256(key.encode("utf-8")).hexdigest()[:8]
    return folder / f"{name}-{code}.json"


def load(path):
    """The record or None. A broken one is an error: it may belong to another chat."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise Refused(f"Запись {path.name} не читается: {exc}. Покажи человеку.") from None
    if not isinstance(data, dict) or not isinstance(data.get("chat"), (str, type(None))):
        raise Refused(f"Запись {path.name} испорчена. Покажи человеку.")
    return data


def save(path, data):
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


@contextlib.contextmanager
def locked(path, wait=10):
    """Chats that take one project at the same moment go one by one. The system frees the lock of a closed program."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "a+b") as handle:
        if os.name == "nt":
            import msvcrt
            lock = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)  # noqa: E731
            free = lambda: msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)  # noqa: E731
        else:
            import fcntl
            lock = lambda: fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)  # noqa: E731
            free = lambda: fcntl.flock(handle, fcntl.LOCK_UN)  # noqa: E731
        end = time.monotonic() + wait
        while True:
            try:
                handle.seek(0)
                lock()
                break
            except OSError:
                if time.monotonic() > end:
                    raise Refused("Запись занята другим чатом. Повтори через минуту.") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            handle.seek(0)
            free()


def quiet(data):
    """Whole hours without news, 0 when the time is not readable."""
    try:
        age = datetime.now().astimezone() - datetime.fromisoformat(data["news"])
        return max(0, int(age.total_seconds() // 3600))
    except (KeyError, TypeError, ValueError):
        return 0


def line(data):
    owner = f"ведёт чат {data['chat']}" if data.get("chat") else "свободен"
    return f"{data.get('project')} · {owner} · дальше: {data.get('next') or '—'} · новости: {data.get('news')}"


def show(folder):
    code, lines = 0, []
    for path in sorted(folder.glob("*.json")):
        try:
            lines.append(line(load(path)))
        except Refused as exc:
            code = 1
            lines.append(str(exc))
    print("\n".join(lines) or "Записей нет: проекты свободны.")
    return code


def change(args, folder):
    chat = args.me or next((os.environ[name] for name in CHAT_IDS if os.environ.get(name)), None)
    if not chat:
        raise Unknown("Не знаю, какой это чат. Придумай ему новое короткое имя и повтори команду с ключом --me <имя>. "
                      "Имя из старых записей не бери: это другой чат.")
    start, top = place(args.project)
    project = start
    if args.command != "take" or not args.separate:
        above = [start, *start.parents]
        for d in above[:above.index(top)] if top else above:  # inside a separate project or, without Git, one that a chat leads now
            try:
                record = load(file_for(folder, d)) or {}
            except Refused:  # it may belong to another chat: decided below, under the lock
                record = {"chat": "?"}
            if record.get("separate") or record.get("chat"):
                project = d
                break
        else:
            project = top or start
    path = file_for(folder, project)
    force = args.command == "take" and args.force
    with locked(path):
        try:
            data = load(path)
        except Refused:
            if not force:
                raise
            os.replace(path, path.with_name(f"{path.name}.broken-{time.time_ns()}"))
            data = None
        owner = (data or {}).get("chat")
        if owner and owner != chat and not force:
            hours = quiet(data)
            old = f" Новостей нет {hours} ч: возможно, тот чат закончил." if hours >= QUIET_HOURS else ""
            part = "" if project not in start.parents else (
                f"\nПапка «{start.name}» лежит внутри него. Человек скажет, что это отдельный проект, — take --separate.")
            raise Refused(f"Проект ведёт другой чат. {line(data)}.{old}\n"
                          f"Не веди его. Спроси человека, кто должен вести; попросит этот чат — take --force.{part}")
        if args.command != "take" and not owner:
            raise Refused("Проект никто не ведёт. Сначала take.")
        data = {"project": str(project), "chat": chat, "next": (data or {}).get("next"),
                "separate": bool((data or {}).get("separate") or args.command == "take" and args.separate),
                "previous": owner if owner != chat else data.get("previous"), "news": now()}
        if args.command == "release":
            data.update(chat=None, previous=chat)
        if args.next is not None:
            data["next"] = args.next
        save(path, data)
    print({"take": "Проект взят.", "update": "Записано.", "release": "Проект освобождён."}[args.command], line(data))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", help="папка записей, если набор не установлен")
    parser.add_argument("--me", help="имя этого чата, если программа его не узнала")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show")
    for name in ("take", "update", "release"):
        command = commands.add_parser(name)
        command.add_argument("project")
        command.add_argument("--me", default=argparse.SUPPRESS, help=argparse.SUPPRESS)  # the key works in any place
        command.add_argument("--next", help="следующий шаг, одной строкой, без личных данных")
        if name == "take":
            command.add_argument("--force", action="store_true", help="человек попросил этот чат вести проект")
            command.add_argument("--separate", action="store_true", help="человек сказал: это отдельный проект внутри большой папки")
    args = parser.parse_args()
    try:
        folder = store(args.dir)
        return show(folder) if args.command == "show" else change(args, folder)
    except (Refused, OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return getattr(exc, "code", 1)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
