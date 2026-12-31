"""Who leads a project: one project, one leading chat.

  python -I lead.py take <project folder> --next "<step>"    take the project
  python -I lead.py update <project folder> --next "<step>"  write down the next step
  python -I lead.py release <project folder>                 set it free
  python -I lead.py show                                     who leads what

Code 1 — another chat leads the project or the record cannot be read: nothing was changed.
Code 3 — the program does not know this chat: repeat with the key --me <name>.
A project is a whole Git folder, its copies (worktree) too. Without Git it is the folder that was named.
take --separate — one big folder holds several projects, and the person said that this one is separate. The program remembers it.
take --force — only when the person plainly asked this chat to lead the project.
The records are beside the rules, in the folder ai-rules-leads. The program does not use the network.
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
        raise Refused("The kit is not installed: run the program from the folder ai-rules/tools or give --dir.")
    return rules.parent / "ai-rules-leads"


def place(value):
    """(folder, top of its Git or None). A folder of a Git worktree becomes the same folder of the main copy."""
    start = Path(value).resolve()
    if not start.is_dir():
        raise Refused(f"No such folder: {value}")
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
        raise Refused(f"The record {path.name} cannot be read: {exc}. Show the person.") from None
    if not isinstance(data, dict) or not isinstance(data.get("chat"), (str, type(None))):
        raise Refused(f"The record {path.name} is broken. Show the person.")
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
                    raise Refused("Another chat is using the record. Try again in a minute.") from None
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
    owner = f"led by chat {data['chat']}" if data.get("chat") else "free"
    return f"{data.get('project')} · {owner} · next: {data.get('next') or '—'} · news: {data.get('news')}"


def show(folder):
    code, lines = 0, []
    for path in sorted(folder.glob("*.json")):
        try:
            lines.append(line(load(path)))
        except Refused as exc:
            code = 1
            lines.append(str(exc))
    print("\n".join(lines) or "No records: the projects are free.")
    return code


def change(args, folder):
    chat = args.me or next((os.environ[name] for name in CHAT_IDS if os.environ.get(name)), None)
    if not chat:
        raise Unknown("I do not know which chat this is. Give it a new short name and repeat the command with the key --me <name>. "
                      "Do not take a name from old records: that is another chat.")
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
            old = f" No news for {hours} h: that chat may have finished." if hours >= QUIET_HOURS else ""
            part = "" if project not in start.parents else (
                f"\nThe folder \"{start.name}\" is inside it. If the person says it is a separate project: take --separate.")
            raise Refused(f"Another chat leads the project. {line(data)}.{old}\n"
                          f"Do not lead it. Ask the person who should; if they ask this chat: take --force.{part}")
        if args.command != "take" and not owner:
            raise Refused("Nobody leads the project. First: take.")
        data = {"project": str(project), "chat": chat, "next": (data or {}).get("next"),
                "separate": bool((data or {}).get("separate") or args.command == "take" and args.separate),
                "previous": owner if owner != chat else data.get("previous"), "news": now()}
        if args.command == "release":
            data.update(chat=None, previous=chat)
        if args.next is not None:
            data["next"] = args.next
        save(path, data)
    print({"take": "Project taken.", "update": "Written down.", "release": "Project is free."}[args.command], line(data))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", help="folder of the records if the kit is not installed")
    parser.add_argument("--me", help="name of this chat if the program does not know it")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show")
    for name in ("take", "update", "release"):
        command = commands.add_parser(name)
        command.add_argument("project")
        command.add_argument("--me", default=argparse.SUPPRESS, help=argparse.SUPPRESS)  # the key works in any place
        command.add_argument("--next", help="the next step, in one line, without personal data")
        if name == "take":
            command.add_argument("--force", action="store_true", help="the person asked this chat to lead the project")
            command.add_argument("--separate", action="store_true", help="the person said: this is a separate project inside a big folder")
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
