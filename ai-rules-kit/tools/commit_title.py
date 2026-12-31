"""One form of titles for Git commits: "SITE-A042 · P1/140 · what is done · Opus 5.6" — code of the record, pipeline / ticket, result, model.

  python -I commit_title.py install --repo "<folder>" [--code SITE] [--published] --consent   turn on in one project, only after a "yes"
  python -I commit_title.py uninstall --repo "<folder>"         turn off, earlier commits stay as they are
  python -I commit_title.py pipelines --repo "<folder>"         make or extend the list of pipelines PIPELINES.md
  python -I commit_title.py find SITE-A042 --repo "<folder>"    find commits: SITE/P1/140, SITE/140, P1, 140, 140-2 work too

Write briefly: git commit -m "140: what is done". The commit-msg hook of the project adds the rest.
  no number     — taken from the name of the branch (t140-…, job-140-…) or from "(ticket 140)", otherwise 0
  round         — a round of fixes, one digit: "140-2: …". "979-993: …" are the tickets from 979 to 993
  code          — SITE-A001 … SITE-A999, SITE-B001 …: every commit gets the next one, do not write it yourself. Two computers may give the same code.
                  The counter did not answer: the title has no code, "SITE/P1/140 · …"
  ✔ after it    — the ticket is closed: "140 ✔: …" or its file got Status: done in the same commit
  P             — number of the pipeline from PIPELINES.md, P0 — not known
  model         — from the line Co-Authored-By or from the end of the title: "140: what is done · gpt-5.2"
Merges, reverts and releases ("v1.2.3") are not changed. A commit is never stopped: on any error the message stays as it was.
--published — for a project with an address on the internet: everyone who sees the project will see the titles. Needs a separate "yes".
Codes: 0 — done, 1 — not allowed or nothing found, 3 — there is no Git on the computer.
"""
import argparse
import contextlib
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))  # under python -I the folder of the script is not in the path
from git_point import NoGit, Refused, find_git

LIST, MARK = "PIPELINES.md", "commit_title.py"
WAIT = 15  # seconds for all the work inside a commit
CODE = r"(?!P\d)[A-Z][A-Z0-9]{1,5}"  # "P1" is a pipeline, not a code
TICKET = r"\d+[a-zа-я]?"
SPAN = r"\d{3,}-\d{3,}"  # "979-993" are tickets, "2026-12" and "10-15" are ordinary text
MANY = rf"(?:{SPAN}|{TICKET}(?:\s*[,+]\s*{TICKET})*)"
ROUND = r"(?:-(?P<round>[1-9]))?"
RECORD = r"[A-Z]\d{3}"
READY = re.compile(rf"(?P<code>{CODE})(?:/|-(?P<record>{RECORD}) · )P(?P<pipe>\d+)/(?P<ticket>{SPAN}|[\w+]+){ROUND}(?P<done> ✔)? · (?P<text>.+)")
SHORT = re.compile(rf"(?:(?P<code>{CODE})[/-])?(?:[PР](?P<pipe>\d+)/)?(?:(?:ticket|тикет|задача)\s+)?#?(?P<ticket>{MANY}){ROUND}\s*(?P<done>✔|done|готово)?\s*:\s+(?P<text>.+)", re.I)
MENTION = re.compile(rf"\((?:ticket|тикет|задача)\s+({TICKET})\)", re.I)
BRANCH = re.compile(rf"(?:^|/)(?:t|job-)({TICKET})(?=-|$)", re.I)
KEEP = re.compile(r"(?:merge|revert|reapply|слияние)\b|(?:fixup|squash|amend)!|(?:(?:release|version|выпуск|версия)\s+)?v?\d+\.\d+|(?:release|version|выпуск|версия)\s+v?\d", re.I)
SCISSORS = re.compile(r"(?m)^\S+ -{24} >8 -{24}\r?$")  # below this line Git shows the changes (commit -v), it is not the message
END = r"(?:closed|done|resolved|wontfix|cancell?ed|закрыт|готово|отмен)"  # any other status: the ticket is open
CLOSED, WAS_OPEN = re.compile(rf"^\+Status: *{END}", re.I | re.M), re.compile(rf"^-Status: *(?!{END})\S", re.I | re.M)
OPEN = re.compile(rf"^Status: *(?!{END})\S", re.I | re.M)
ROW, CELL = re.compile(r"\s*\|\s*P\d+\s*\|"), re.compile(r"(?<!\\)\|")  # "\|" inside a cell is no border
SIGNED = re.compile(r"[A-Za-z][A-Za-z-]*-by: ", re.I)
LAST = re.compile(r"(Last number|Последний номер): P(\d+)")  # the second is in the lists made by the kits up to 1.2.0
MODEL = re.compile(r"\b(?:claude[ -](?P<c>opus|sonnet|haiku|fable)[ -](?P<cv>\d+(?:[.-]\d{1,2}(?!\d))?)"
                   r"|gpt[ -](?P<g>\d+(?:\.\d+)?)(?:[ -](?P<gt>[a-z]+))?"
                   r"|gemini[ -](?P<m>\d+(?:\.\d+)?)(?:[ -](?P<mt>[a-z]+))?)", re.I)
LATIN = {**dict(zip("абвгдеёжзийклмнопрстуфхцчшщыэюяіїєґәғқңөұүһ",
                    "a b v g d e e zh z i y k l m n o p r s t u f h c ch sh sch y e yu ya i i e g a g k n o u u h".split())), "ъ": "", "ь": "", "ß": "ss"}
HEAD = "| No. | Ticket folder | Goal | Start | End | Result |\n|---|---|---|---|---|---|\n"


def model_name(text, whole=False):
    """«Claude Opus 5.6 <…>», claude-opus-5-6 → Opus 5.6; gpt-5.2-codex → GPT 5.2 Codex. Unknown → ""."""
    m = (MODEL.fullmatch if whole else MODEL.search)((text or "").replace("_", "-"))
    if not m:
        return ""
    if m["c"]:
        return f"{m['c'].title()} {m['cv'].replace('-', '.')}"
    name, number, kind = ("GPT", m["g"], m["gt"]) if m["g"] else ("Gemini", m["m"], m["mt"])
    return f"{name} {number}" + (f" {kind.title()}" if kind else "")


def code_from(name):
    """Code from the name of the folder: first letters of the words, of a single word its beginning. Fewer than two letters: ""."""
    plain = "".join(LATIN.get(c, c) for c in unicodedata.normalize("NFC", name).lower())
    plain = "".join(c for c in unicodedata.normalize("NFKD", plain) if not unicodedata.combining(c))
    words = re.findall(r"[a-z]+", plain)
    code = "".join(word[0] for word in words) if len(words) > 1 else "".join(words)
    return code[:4].upper() if len(code) > 1 else ""


def rank(record):
    """SITE-A001 → 1, SITE-A999 → 999, SITE-B001 → 1000."""
    return (ord(record[-4]) - 65) * 999 + int(record[-3:])


@contextlib.contextmanager
def locked(path, wait=4):
    """A lock of the system: it goes with the process, even with one that was stopped by force."""
    with open(path, "a+b") as file:
        if os.name == "nt":
            import msvcrt
            hold, free = (lambda mode=mode: (file.seek(0), msvcrt.locking(file.fileno(), mode, 1)) for mode in (msvcrt.LK_NBLCK, msvcrt.LK_UNLCK))
        else:
            import fcntl
            hold, free = (lambda mode=mode: fcntl.flock(file, mode) for mode in (fcntl.LOCK_EX | fcntl.LOCK_NB, fcntl.LOCK_UN))
        end = time.monotonic() + wait
        while True:
            try:
                hold()
                break
            except OSError:
                if time.monotonic() > end:
                    raise Refused(f"the counter is busy for more than {wait} s") from None
                time.sleep(0.03)
        try:
            yield
        finally:
            free()


def cells(line):
    return CELL.split(line.strip().strip("|"))


def own_table(lines):
    """Line numbers of our table: (head, [pipelines]). Other tables in the same file are not touched. None of ours: (None, [])."""
    head = next((n for n, line in enumerate(lines) if [c.strip() for c in cells(line)[:2]] in (["No.", "Ticket folder"], ["№", "Папка задач"])), None)
    rows, gap = [], False
    for n in range(head + 1 if head is not None else len(lines), len(lines)):
        if not lines[n].strip():
            gap = True  # an empty line inside the table: more pipelines may follow
        elif ROW.match(lines[n]):
            rows.append(n)
        elif gap or not lines[n].lstrip().startswith("|"):
            break
    return head, rows


class Project:
    def __init__(self, folder=".", inside=False):
        self.program, self.cwd = find_git(), Path(folder).resolve()
        # Inside a commit Git itself says which list of files it writes. Outside, GIT_… set by others only get in the way.
        self.env = {k: v for k, v in os.environ.items() if inside or not k.startswith("GIT_")}
        if not self.cwd.is_dir():
            raise Refused(f"No such folder: {folder}")
        common = self.git("rev-parse", "--git-common-dir")
        if not common:
            raise Refused(f"Git is not on in the folder {self.cwd} or cannot be opened")
        self.common = (self.cwd / common).resolve()
        top = self.git("rev-parse", "--show-toplevel")
        if not top:
            raise Refused(f"{self.cwd} is a folder of Git itself, not a project")
        self.top = Path(top).resolve()
        if not inside and not os.path.samefile(self.top, self.cwd):
            raise Refused(f"Git is on not here but in a folder above: {self.top}. Ask the person; if they agree, repeat with --repo \"{self.top}\"")
        # A separate working copy has its tickets and the list of pipelines in the main folder.
        self.main = self.common.parent if self.common.name == ".git" else self.top

    def git(self, *args, cwd=None, timeout=60):
        done = subprocess.run([self.program, "-c", "core.quotepath=false", "-c", "core.fsmonitor=false", *args], cwd=cwd or self.cwd, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, env=self.env)
        return done.stdout.strip() if done.returncode == 0 else ""

    def code(self):
        return self.git("config", "--local", "kit-title.code") or code_from(self.main.name)

    def next_record(self, own):
        """The code of a new record: one more than the last one given here and the newest ones in the history (they may come from another computer)."""
        with locked(self.common / "kit-title.lock"):
            stored = self.git("config", "--local", "kit-title.last")
            last = rank(stored) if re.fullmatch(f"{own}-{RECORD}", stored) else 0
            try:
                titles = self.git("log", "--all", "-n", "50", "-E", f"--grep=^{own}-[A-Z][0-9]{{3}} ", "--format=%s", timeout=4)
            except subprocess.TimeoutExpired:
                if not last:  # a huge history and nothing to count from
                    raise
                titles = ""
            number = max([last, *map(rank, re.findall(rf"(?m)^({own}-{RECORD}) · P\d", titles))]) + 1
            if number > 26 * 999:
                raise Refused(f"the codes of {own} have run out")
            record = f"{own}-{chr(65 + (number - 1) // 999)}{(number - 1) % 999 + 1:03d}"
            self.git("config", "--local", "kit-title.last", record)
            if self.git("config", "--local", "kit-title.last") != record:
                raise Refused("Git did not save the number of the record")
        return record

    def issues(self):
        """Folders with tickets: issues of the project and .scratch/<pipeline>/issues."""
        return [f for f in [self.main / "issues", *sorted(self.main.glob(".scratch/*/issues"))] if f.is_dir()]

    def key(self, issues):
        return issues.relative_to(self.main).as_posix()

    def pipelines(self):
        """{ticket folder: (number, is it finished)}"""
        try:
            text = (self.main / LIST).read_text(encoding="utf-8-sig")
        except (OSError, ValueError):
            return {}
        lines = text.splitlines()
        rows = [cells(lines[n]) for n in own_table(lines)[1]]
        return {r[1].strip().strip("`"): (int(r[0].strip()[1:]), bool(r[4].strip("—- "))) for r in rows if len(r) >= 5}

    def files(self, ticket):
        first = re.match(TICKET, ticket)[0]
        found = ((f, re.match(rf"({TICKET})(?=[-.])", f.name.lower())) for folder in self.issues() for f in folder.glob("*.md"))
        return [f for f, m in found if m and m[1].lstrip("0") == first.lstrip("0")]

    def place(self, ticket, wanted):
        """-> (number of the pipeline, file of the ticket or None, reminder)"""
        known, files = self.pipelines(), self.files(ticket) if ticket != "0" else []
        number = lambda f: known.get(self.key(f.parent), (0, False))  # noqa: E731
        if wanted is not None:
            files = [f for f in files if number(f)[0] == wanted]
            return wanted, files[0] if len(files) == 1 else None, ""
        if len(files) > 1:  # one number in several pipelines: the running one is taken if there is only one
            files = [f for f in files if self.key(f.parent) in known and not number(f)[1]]
            if len(files) != 1:
                return 0, None, f"ticket {ticket} is in several pipelines, P0 was set. Write it with the number: \"P2/{ticket}: …\""
        if files:
            missing = self.key(files[0].parent) not in known
            return number(files[0])[0], files[0], f"the folder {self.key(files[0].parent)} is not in {LIST}: run the command pipelines" if missing else ""
        running = [n for n, closed in known.values() if not closed]
        return running[0] if len(running) == 1 else 0, None, ""  # several are running: no guessing


def build(message, project, comment=""):
    """-> (new message, reminder). comment is the comment sign if an editor was opened."""
    lines = message.split("\n")
    at = next((n for n, line in enumerate(lines) if line.strip() and not (comment and line.startswith(comment))), None)
    subject = lines[at].strip() if at is not None else ""
    if not subject or KEEP.match(subject):
        return message, ""
    if all(SIGNED.match(line) for line in lines if line.strip() and not (comment and line.startswith(comment))):
        return message, ""  # only signatures (commit -s): the person wrote nothing, Git cancels the commit itself
    own, ready = project.code(), READY.fullmatch(subject)
    if not own or ready and ready["code"] != own:  # the commit was brought from another project
        return message, ""
    # A code written by hand before a ticket number gives way to the counter: "SITE-A042 · 140: …". Before other text it is a mention and stays.
    found = ready or SHORT.fullmatch(re.sub(rf"^{own}-{RECORD} · ", "", subject))
    if found and found["code"] and found["code"].upper() != own:  # "utf-8: …" is not ticket 8
        found = None
    if found:
        ticket = re.sub(r"\s*[,+]\s*", "+", found["ticket"]).lower()
    else:
        guess = MENTION.search(subject) or BRANCH.search(project.git("symbolic-ref", "--short", "-q", "HEAD"))
        ticket = guess[1].lower() if guess else "0"
    pipe, file, note = project.place(ticket, int(found["pipe"]) if found and found["pipe"] else None)
    done = bool(found and found["done"])
    if file and not done and not re.search(r"[+-]", ticket):  # two tickets in one commit: ✔ only by hand
        change = project.git("diff", "--cached", "--no-color", "--no-ext-diff", "-U0", "--", file.relative_to(project.main).as_posix(), cwd=project.top)
        done = bool(CLOSED.search(change) and WAS_OPEN.search(change))  # moving a closed ticket is not closing it
    text = found["text"].strip() if found else subject
    body, _, end = text.rpartition(" · ")
    model = model_name(end, whole=True) or model_name("claude " + end, whole=True)
    if body and model:  # the model is named already
        text = body
    else:
        model = next(filter(None, map(model_name, re.findall(r"(?im)^Co-Authored-By:\s*([^<\n]+)", message))), "")
    record = f"{own}-{ready['record']}" if ready and ready["record"] else ""  # the commit is written anew (amend, rebase): its code stays
    if not record:
        try:
            record = project.next_record(own)
        except Exception as exc:  # the commit matters more than its code
            print(f"{MARK}: the title has no code: {type(exc).__name__}: {exc}", file=sys.stderr)
    turn = f"-{found['round']}" if found and found["round"] else ""
    lines[at] = f"{f'{record} · ' if record else f'{own}/'}P{pipe}/{ticket}{turn}{' ✔' if done else ''} · {text}" + (f" · {model}" if model else "")
    if ticket == "0" and not note:
        note = "no ticket number, 0 was set. Next time: git commit -m \"<number>: <what is done>\""
    return "\n".join(lines), note


def untouched(message, comment, project):
    """The template commit.template was not touched: Git cancels the commit itself, we do not interfere."""
    template = project.git("config", "--type=path", "commit.template")
    if not template or not (project.top / template).is_file():
        return False
    text = lambda s: [x.rstrip() for x in s.splitlines() if x.strip() and not x.startswith(comment)]  # noqa: E731
    return text(message) == text((project.top / template).read_text(encoding="utf-8-sig", errors="replace"))


def hook(path):
    path, project = Path(path).resolve(), Project(inside=True)
    if any((project.cwd / project.git("rev-parse", "--git-path", name)).exists() for name in ("MERGE_HEAD", "REVERT_HEAD")):
        return
    if project.git("config", "i18n.commitEncoding").lower() not in ("", "utf-8", "utf8"):
        return  # Git will write the commit in another encoding and our signs would break
    if project.git("remote") and project.git("config", "--local", "--type=bool", "kit-title.published") != "true":
        print(f"{MARK}: the project now has an address on the internet, the title was not changed. Ask the person: install --published", file=sys.stderr)
        return
    before = path.read_bytes().decode("utf-8-sig")
    comment = ""
    if os.environ.get("GIT_EDITOR") != ":":  # Git sets ":" when no editor was opened: then "#" is ordinary text
        comment = project.git("config", "core.commentString") or project.git("config", "core.commentChar")
        comment = comment if comment and comment != "auto" else "#"
    cut = SCISSORS.search(before) if comment else None
    before, tail = (before[:cut.start()], before[cut.start():]) if cut else (before, "")
    if comment and untouched(before, comment, project):
        return
    text, note = build(before, project, comment)
    if text != before:
        draft = path.with_name(path.name + ".kit")
        draft.write_bytes((text + tail).encode("utf-8"))
        os.replace(draft, path)
    if note:
        print(f"{MARK}: {note}", file=sys.stderr)


def too_long():
    """Git hangs or the computer is busy: the commit goes on with the old title."""
    try:
        os.write(2, f"{MARK}: title not changed: no time within {WAIT} s\n".encode("utf-8"))
    finally:
        os._exit(0)


def find(query, project):
    record = re.fullmatch(f"{CODE}-{RECORD}", query.strip(), re.I)
    m = record or re.fullmatch(rf"(?:({CODE})(?:[/-]|$))?(?:P(\d+)(?:/|$))?(?:({SPAN}|{TICKET})(?:-([1-9]))?)?", query.strip(), re.I)
    if not record and (not m or not any(m.groups())):
        raise Refused("What to look for: SITE-A042, SITE/P1/140, SITE/140, P1, 140 or 140-2")
    code, pipe, ticket, turn = ("", "", "", "") if record else ((m[1] or "").upper(), m[2], (m[3] or "").lower(), m[4])
    head = rf"{code or CODE}(?:/|-{RECORD} · )P{pipe or '[0-9]+'}/"  # with a code and as it was before the codes
    pattern = re.compile(rf"{record[0].upper()} · " if record else head + (rf"(?:\w+\+)*{ticket}(?!\w)" + (f"-{turn}(?!\\d)" if turn else "") if ticket else ""))
    span = re.compile(rf"{head}(\d{{3,}})-(\d{{3,}})(?!\d)")
    inside = lambda title: ticket.isdigit() and not turn and (s := span.match(title)) and int(s[1]) <= int(ticket) <= int(s[2])  # noqa: E731
    old = ticket and not pipe and not turn and re.compile(rf"(?:ticket |тикет |задача )?#?{ticket}(?: ✔)?[:,]|.*\((?:ticket|тикет|задача) {ticket}\)", re.I)  # commits from before it was turned on
    rows = (line.split("\x1f") for line in project.git("log", "--all", "--date=format:%d.%m.%Y %H:%M", "--format=%ad%x1f%h%x1f%s").splitlines())
    return [f"{day} | {commit} | {title}" for day, commit, title in rows if pattern.match(title) or inside(title) or old and old.match(title)]


def goal(folder):
    for name in ("PLAN.md", "plan.md", "SPEC.md", "spec.md"):
        if (folder / name).is_file() and (m := re.search(r"(?m)^# (.+)$", (folder / name).read_text(encoding="utf-8-sig", errors="replace"))):
            return m[1].replace("|", "/").strip()[:90]
    return folder.name


def sync(project):
    """New folders with tickets get the next number; numbers are never repeated. Finished rows are not changed, except an empty end and a result written by this program."""
    path = project.main / LIST
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else f"# Pipelines — {project.main.name}\n\nThe number P stands in every Git commit: `code of the record · P-number/ticket`. Numbers are never repeated. Last number: P0\n\n{HEAD}"
    known, facts = project.pipelines(), {}
    for folder in project.issues():
        issues = [f.read_text(encoding="utf-8-sig", errors="replace") for f in folder.glob("*.md")]
        if issues:
            stamps = [int(x) for x in project.git("log", "--format=%ct", "--", ".", cwd=folder).split()] or [int(f.stat().st_mtime) for f in folder.glob("*.md")]
            facts[project.key(folder)] = min(stamps), max(stamps), len(issues), sum(bool(OPEN.search(t)) for t in issues)
    day = lambda s: time.strftime("%d.%m.%Y", time.localtime(s))  # noqa: E731
    before, stored = text, LAST.search(text)
    rows, last = [], max([n for n, _ in known.values()] + [int(stored[2]) if stored else 0])  # the row was removed, the number is still taken
    for name, (first, end, total, left) in sorted(facts.items(), key=lambda x: (x[1][0], x[0])):
        if name not in known:
            last += 1
            rows.append(f"| P{last} | `{name}` | {goal((project.main / name).parent)} | {day(first)} | {'' if left else day(end)} | {f'open {left} of {total}' if left else f'closed: {total}'} |")
    lines = text.rstrip("\n").split("\n")
    head, own = own_table(lines)
    for n in own:
        cell = cells(lines[n])
        fact = facts.get(cell[1].strip().strip("`")) if len(cell) >= 6 else None
        if fact and not fact[3] and not cell[4].strip("—- "):
            cell[4] = f" {day(fact[1])} "
            if re.match(r"\s*(open|открыто|$)", cell[5]):
                cell[5] = f" closed: {fact[2]} "
            lines[n] = "|" + "|".join(cell) + "|"
        elif fact and fact[3] and re.match(r"\s*(?:closed|закрыто): \d+\s*$", cell[5]):  # the program set the end, tickets have appeared again
            cell[4], cell[5] = "  ", f" open {fact[3]} of {fact[2]} "
            lines[n] = "|" + "|".join(cell) + "|"
    if rows and head is None:
        lines += ["", *HEAD.rstrip("\n").split("\n")]
        head = len(lines) - 2
    if rows:
        end = own[-1] if own else head + 1  # head + 1 is the line under the head
        lines[end + 1:end + 1] = rows  # right under the table, not at the end of the file
    text = "\n".join(lines) + "\n"
    text = LAST.sub(lambda m: f"{m[1]}: P{last}", text, count=1) if stored else text + (f"\nLast number: P{last}\n" if last else "")
    if text != before and (rows or known):
        path.write_bytes(text.encode("utf-8"))
    return len(rows)


OLD_HOOK = f"#!/bin/sh\n# {MARK}: единый заголовок записи. Запись не останавливает никогда.\n"


def hook_text():
    """The program or Python is gone: the commit goes on as usual."""
    python, tool = (shlex.quote(Path(p).as_posix()) for p in (sys.executable, Path(__file__).resolve()))
    return f"#!/bin/sh\n# {MARK}: one form of commit titles. Never stops a commit.\n[ -f {tool} ] && {python} -I {tool} hook \"$1\"\nexit 0\n"


def hook_place(project):
    folder = (project.cwd / project.git("rev-parse", "--git-path", "hooks")).resolve()
    path = project.common / "hooks" / "commit-msg"  # our hook is only ever here, even if Git was pointed to another folder later
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() and not path.is_symlink() else ""
    # What the person added makes the hook their own. The paths to Python and the program may have changed.
    start = hook_text().partition("[ -f ")[0]
    start = f"(?:{re.escape(start)}|{re.escape(OLD_HOOK)})"  # an update must know the hook of the kits up to 1.2.0
    ours = re.fullmatch(start + r"\[ -f [^\n]+ \] && [^\n]+ -I [^\n]+ hook \"\$1\"\nexit 0\n", text) is not None
    if not ours and f"# {MARK}:" in text:
        raise Refused(f"Somebody added to the hook {path}. It is not changed: show the person what was added")
    return folder, path, ours


def install(project, code, published, consent):
    folder, path, ours = hook_place(project)
    if folder != project.common / "hooks":
        raise Refused(f"The project has its own folder of Git hooks (core.hooksPath): {folder}. All projects may share it, it is not changed")
    if os.path.lexists(path) and not ours:
        raise Refused(f"The project already has its own commit-msg hook: {path}. It is not changed")
    code = (code or project.code()).upper()
    if not re.fullmatch(CODE, code):
        raise Refused("Name the code of the project: --code, 2 to 6 Latin letters and digits, a letter first")
    if project.git("remote") and not published:
        raise Refused("The project has an address on the internet: everyone who sees the project will see the ticket numbers and the model in the titles. Tell the person; after a separate \"yes\" repeat with --published")
    if not consent:
        raise Refused(f"The titles of all new commits in {project.top}, the person's own too, will look like this: \"{code}-A001 · P1/140 · what is done · model\". Earlier ones do not change. After a \"yes\" repeat with --consent")
    for name, value in (("code", code), ("published", str(bool(published)).lower())):
        project.git("config", "--local", f"kit-title.{name}", value)
    if project.git("config", "--local", "kit-title.code") != code:
        raise Refused("Git did not save the code of the project in its settings")
    folder.mkdir(parents=True, exist_ok=True)
    with open(path, "wb" if ours else "xb") as file:  # x: a hook of others that appeared this very second is not overwritten
        file.write(hook_text().encode("utf-8"))
    path.chmod(0o755)
    return f"On: {project.top}. The code of the project is {code}. Write: git commit -m \"140: what is done\""


def uninstall(project):
    _, path, ours = hook_place(project)
    if not ours:
        return "The titles are not turned on here"
    os.replace(path, path.with_name("commit-msg.kit-off"))  # Git does not run such a file
    return f"Off: {project.top}. Earlier titles stay"


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["hook"]:
        try:  # the title is a convenience, the commit matters more
            hook(args[1])
        except Exception as exc:
            print(f"{MARK}: title not changed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 0
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("install", "uninstall", "pipelines", "find"):
        sub = commands.add_parser(command)
        sub.add_argument("--repo", required=True)
        if command == "find":
            sub.add_argument("query")
        if command == "install":
            sub.add_argument("--code")
            sub.add_argument("--published", action="store_true")
            sub.add_argument("--consent", action="store_true")
    args = parser.parse_args(args)
    try:
        project = Project(args.repo)
        if args.command == "find":
            rows = find(args.query, project)
            print("\n".join(rows) or "Nothing found")
            return int(not rows)
        print(install(project, args.code, args.published, args.consent) if args.command == "install" else
              uninstall(project) if args.command == "uninstall" else f"New pipelines: {sync(project)}. List: {project.main / LIST}")
    except NoGit as exc:
        print(exc, file=sys.stderr)
        return 3
    except (Refused, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Not done: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["hook"]:
        guard = threading.Timer(WAIT, too_long)
        guard.daemon = True
        guard.start()
    sys.exit(main())
