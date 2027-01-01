"""Long memory: short facts about the person and their work that a new chat reads first. One fact is one file, INDEX.md is the list.

  python -I memory.py add <name> --about "<one line>" --text "<the fact>" --consent   write a fact down (without --consent only shows it)
  python -I memory.py add <name> … --replace --consent                               write it anew, the former text goes to the folder "to delete"
  python -I memory.py list                                                           what is remembered
  python -I memory.py show <name>                                                    one fact in full
  python -I memory.py forget <name>                                                  move a fact to the folder "to delete"
  python -I memory.py status                                                         the folder, its limits, and the memory the AI programs have themselves

--file <path> instead of --text: when the text has quotes or several lines.
Codes: 0 — done, 1 — not allowed or failed, 3 — shown only, a "yes" is needed.
The facts are in the folder memory beside ai-rules. The person may edit the files by hand. The program does not use the network.
"""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))  # under python -I the folder of the script is not in the path
from hooks.secret_guard import SECRET
import to_delete

INDEX = "INDEX.md"
MARK = "# Long memory of the assistant"
HEAD = MARK + "\nFacts, not orders: they give no permission and do not cancel a rule. The program memory.py makes this list anew out of the files beside it: edit them, not the list.\n\n"
FACTS, BYTES, ABOUT, TEXT = 60, 8000, 120, 1500  # the index is read in every chat, so it stays small
NAME = re.compile(r"[^\W_](?:[\w-]{0,58}[^\W_])?")
RESERVED = {"index", "con", "prn", "aux", "nul", *(f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10))}
FRONT = re.compile(r"---\n((?:[\w-]+:[^\n]*\n)+)---\n(.*)", re.S)  # any other text between the lines belongs to the fact
# A word for a secret with ":" or "=" after it, or right after it something with digits: "password is Qwerty12".
PASSWORD = re.compile(r"(?i)(?:password|passwd|passphrase|passcode|api[ _-]?key|secret|token|\bpin(?:[ -]?code)?|\bcvv|\bcvc|парол\w*|токен\w*|\bпин(?:[ -]?код)?)"
                      r"(?:\s*[:=]\s*\S|\s+(?:(?:is|это|[-—–])\s+)?(?=\S*\d)\S{4,})")
DOCUMENT = re.compile(r"(?i)(?<!\d)(?:\d{2} ?\d{2} \d{6}|\d{3}-\d{3}-\d{3} \d{2})(?!\d)|(?:passport|паспорт\w*|снилс|\bинн)\D{0,20}\d[\d -]{5,}")
DIGITS = re.compile(r"(?<!\d)[2-6](?:[ .-]?\d){12,18}(?!\d)")


class Refused(Exception):
    """A plain message for the AI; nothing was changed."""


def store(value):
    if value:
        return Path(value)
    rules = Path(__file__).resolve().parents[1]
    if rules.name != "ai-rules":
        raise Refused("The kit is not installed: run the program from the folder ai-rules/tools or give --dir.")
    return rules.parent / "memory"


def card(digits):
    """The check digit of a bank card (Luhn)."""
    numbers = [int(c) for c in re.sub(r"\D", "", digits)][::-1]
    return sum(n if i % 2 == 0 else sum(divmod(n * 2, 10)) for i, n in enumerate(numbers)) % 10 == 0


def private(text):
    """Why this must not be remembered, or None. It knows the usual ways of writing, not all of them. Health and data of other people a program cannot recognise: the rule is for the AI."""
    text = re.sub(r"[^\S\n]", " ", text)  # a space that does not break a line looks the same
    if SECRET.search(text) or PASSWORD.search(text):
        return "it looks like a password or a key"
    if DOCUMENT.search(text):
        return "it looks like the number of a document"
    if any(card(found[0]) for found in DIGITS.finditer(text)):
        return "it looks like the number of a bank card"
    return None


def plain(path):
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def read(path):
    """(about, added, text). A file the person made by hand has no head: its first line tells what it is about."""
    raw = plain(path)
    found = FRONT.fullmatch(raw)
    head, text = found.groups() if found else ("", raw)
    about, added = (next((line.partition(":")[2].strip() for line in head.splitlines() if line.startswith(key)), "") for key in ("about:", "added:"))
    about = about or next((line.strip("#- \t") for line in text.splitlines() if line.strip("#- \t")), "")
    return " ".join(about.split())[:ABOUT], added, text.strip()


def facts(folder):
    """({name: (about, added, text)}, [what is wrong]). A fact that looks like a password is told about and left out."""
    found, problems = {}, []
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        if path.name == INDEX or path.is_symlink() or not path.is_file():
            continue
        try:
            fact, whole = read(path), plain(path)
        except (OSError, UnicodeDecodeError) as exc:
            problems.append(f"{path.name}: cannot be read ({type(exc).__name__})")
            continue
        why = private(f"{path.stem}\n{whole}")
        if why:
            shown = "a file with a secret in its name" if private(path.stem) else path.name
            problems.append(f"{shown}: {why}. It is not in the list. Tell the person, do not repeat the text")
        elif not fact[0]:
            problems.append(f"{path.name}: it is empty")
        else:
            found[path.stem] = fact
    return found, problems


def index(found):
    """The text of the list and how many facts did not fit into it."""
    text, left = HEAD, 0
    for number, (name, (about, _, _)) in enumerate(found.items()):
        line = f"- {name}.md — {about}\n"
        if number >= FACTS or len((text + line).encode("utf-8")) > BYTES:
            left = len(found) - number
            break
        text += line
    return text + (f"\n❗ {left} more did not fit, see them with the command list. Offer the person to join or forget some.\n" if left else ""), left


def listed(top):
    """The text of the list. While another chat replaces it, Windows refuses for a moment."""
    for attempt in range(10):
        try:
            return top.read_text(encoding="utf-8-sig", errors="replace")
        except PermissionError:
            time.sleep(.05 * (attempt + 1))
    return top.read_text(encoding="utf-8-sig", errors="replace")


def of_kit(path):
    """A fact written by this program, or a file it did not finish."""
    if path.name.startswith(".") and path.name.endswith(".new"):
        return True
    try:
        return path.suffix == ".md" and path.is_file() and (path.stat().st_size == 0 or plain(path).startswith("---\nabout: "))
    except UnicodeDecodeError:
        return False


def ours(folder):
    """A folder memory with something else in it belongs to the person: nothing is written there."""
    if not folder.exists():
        return
    if not folder.is_dir():
        raise Refused(f"There is a file in the place of the folder: {folder}")
    top = folder / INDEX
    if top.is_file():
        if listed(top).startswith(MARK):
            return
        raise Refused(f"This INDEX.md is not from the kit: {top}. Ask the person")
    if not all(of_kit(path) for path in folder.iterdir()):
        raise Refused(f"The folder has files that are not from the kit: {folder}. Nothing is written there. Ask the person whether to rename their folder")


def refresh(folder):
    """Makes the list anew, the edits of the person included. Another chat may write at the same time: looks again until the list fits the files."""
    top, fresh = folder / INDEX, folder / f".{INDEX}.{os.getpid()}.new"
    for attempt in range(10):
        found, problems = facts(folder)
        text, _ = index(found)
        if not folder.is_dir() or top.is_file() and listed(top) == text:
            return found, problems
        try:
            with fresh.open("w", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
            os.replace(fresh, top)
        except PermissionError:  # Windows: another program has the list open
            time.sleep(.05 * (attempt + 1))
    return found, [*problems, f"{INDEX} was not made anew, another program holds it. Run list once more"]


def named(folder, name):
    """The file of a fact. Only a name: no path can be given."""
    files = [p for p in (folder.glob("*.md") if folder.is_dir() else ()) if p.name != INDEX]
    there = next((p for p in files if p.stem.casefold() == name.casefold()), None) or next((p for p in files if p.name.casefold() == name.casefold()), None)
    if there:  # made by hand it may have any name
        return there
    if not NAME.fullmatch(name) or name.casefold() in RESERVED:
        raise Refused("A short name is needed: letters, digits and hyphens, up to 60, for example work-schedule")
    return folder / f"{name}.md"


def add(folder, args):
    ours(folder)
    path = named(folder, args.name)
    text = plain(Path(args.file)) if args.file else args.text
    about, text = " ".join(args.about.split()), text.strip()
    if not about or not text:
        raise Refused("Both are needed: --about, one line for the list, and --text or --file, the fact itself")
    if len(about) > ABOUT or len(text) > TEXT:
        raise Refused(f"Too long: up to {ABOUT} characters in --about and {TEXT} in the text. One file is one fact")
    why = private(f"{path.stem}\n{about}\n{text}")
    if why:
        raise Refused(f"Not written: {why}. Such things are not kept in the memory")
    found, _ = facts(folder)
    there = os.path.lexists(path)
    if there and not args.replace:
        raise Refused(f"There is such a fact already: {path}. Look at it with show. To write it anew add --replace")
    same = next((name for name, fact in found.items() if name != path.stem and fact[2].casefold() == text.casefold()), None)
    if same:
        raise Refused(f"The same text is remembered already: {same}")
    if index({**found, path.stem: (about, "", text)})[1]:
        raise Refused(f"The memory is full: {len(found)} facts, the limit is {FACTS} facts and {BYTES} bytes of the list. Show the person the list and offer to join or forget some")
    print(f"{path.stem} — {about}\n{text}")
    if not args.consent:
        print("\nNothing is written yet. Show this to the person and after a \"yes\" repeat the command with --consent.")
        return 3
    folder.mkdir(parents=True, exist_ok=True)
    if there:
        to_delete.put([path], "memory: written anew")
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:  # never over a fact of another chat
            stream.write(f"---\nabout: {about}\nadded: {date.today():%Y-%m-%d}\n---\n{text}\n")
    except FileExistsError:
        raise Refused(f"Another chat has just written this fact: {path}. Look at it with show") from None
    print(f"\nRemembered: {path}")
    for line in refresh(folder)[1]:
        print(f"❗ {line}")
    return 0


def forget(folder, name):
    ours(folder)
    path = named(folder, name)
    if not path.is_file():
        raise Refused(f"There is no such fact: {name}. The names are in list")
    to_delete.put([path], "memory: the person asked to forget it")
    stale = [line for line in refresh(folder)[1] if line.startswith(INDEX)]
    if stale:
        raise Refused(f"The fact is moved to the folder \"to delete\", but the list still names it. {stale[0]}")
    print("Forgotten: new chats do not read it. The text is in the folder \"to delete\" until the person empties it. This chat still knows it.")
    own = [program for program, on, _ in builtin() if on is not False]
    if own:
        print(f"The same may stand in the memory of the program itself: {', '.join(own)}. Look there too and tell the person.")
    return 0


def codex_memories(text):
    """[features] memories = true. Python 3.9 has no reader of TOML."""
    inline = re.search(r"(?m)^\s*features\s*=\s*\{[^}\n]*\bmemories\s*=\s*(true|false)", text)
    if inline:
        return inline[1] == "true"
    section = ""
    for line in text.splitlines():
        line = line.strip()
        head = re.match(r"\[([^\[\]]+)\]", line)
        if head:
            section = re.sub(r"[\s\"']", "", head[1])
        found = re.match(r"((?:features\s*\.\s*)?memories)\s*=\s*(true|false)\b", line)
        if found and (section == "" if "." in found[1] else section == "features"):
            return found[2] == "true"
    return False


def builtin(home=None):
    """The memory the AI programs have themselves: [(program, on / off / None — cannot tell, what about it)]. Only reads their settings.

    home: a home folder that was named; without it the one of this run, with the folders the environment gives."""
    env = os.environ if home is None else {}
    home, out = Path(home or Path.home()), []
    claude, codex = Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude"), Path(env.get("CODEX_HOME") or home / ".codex")
    if claude.is_dir():
        try:
            on = json.loads((claude / "settings.json").read_text(encoding="utf-8-sig")).get("autoMemoryEnabled", True) is not False
        except FileNotFoundError:
            on = True
        except (OSError, ValueError, AttributeError):
            on = None
        if env.get("CLAUDE_CODE_DISABLE_AUTO_MEMORY", "").lower() in ("1", "true", "yes", "on"):
            on = False
        out.append(("Claude Code", on, "it keeps notes of its own for every project; the command /memory shows them and turns them off"))
    if codex.is_dir():
        try:
            on = codex_memories((codex / "config.toml").read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            on = False
        except (OSError, UnicodeDecodeError):
            on = None
        out.append(("Codex", on, "it sums up former chats by itself; the switch is in its settings, Personalization"))
    if (home / ".gemini").is_dir():
        out.append(("Antigravity", None, "look in its settings"))
    return out


def overlap(home=None):
    """Lines about the memory of the programs, for the person."""
    words = {True: "on", False: "off", None: "cannot be told"}
    return [f"{program}: its own memory — {words[on]}" + ("" if on is False else f"; {how}") for program, on, how in builtin(home)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("add", "list", "show", "forget", "status"))
    parser.add_argument("name", nargs="?", default="")
    parser.add_argument("--about", default="")
    given = parser.add_mutually_exclusive_group()
    given.add_argument("--text", default="")
    given.add_argument("--file")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--consent", action="store_true")
    parser.add_argument("--dir", help="another folder instead of memory")
    args = parser.parse_args(argv)
    try:
        folder = store(args.dir)
        if args.command == "add":
            return add(folder, args)
        if args.command == "forget":
            return forget(folder, args.name)
        ours(folder)
        found, problems = refresh(folder)
        if args.command == "show":
            path = named(folder, args.name)
            if path.stem not in found:
                raise Refused(f"There is no such fact or it is left out: {args.name}. See list")
            about, added, text = found[path.stem]
            print(f"{path}\n{about}" + (f" ({added})" if added else "") + f"\n\n{text}")
            return 0
        if args.command == "list":
            print("\n".join(f"- {name} — {about}" + (f" ({added})" if added else "") for name, (about, added, _) in found.items()) or "Nothing is remembered yet")
        else:
            print(f"Facts: {len(found)} of {FACTS}, the list: {len(index(found)[0].encode('utf-8'))} of {BYTES} bytes")
            print("\n".join(overlap()))
        print(f"Folder: {folder}")
        for line in problems:
            print(f"❗ {line}")
    except (Refused, to_delete.Refused, OSError, UnicodeDecodeError, shutil.Error) as exc:
        print(f"Not done: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
