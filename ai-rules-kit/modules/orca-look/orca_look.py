"""The look of Orca: numbers and signs of the tabs, projects with their own names, tasks in branches of their own.

  look                                   — show how things are now. Changes nothing
  on --start <folder>                    — turn on: the starting project and numbers for new tabs of Claude, Codex and Antigravity
  off                                    — turn off and give the names back
  project <folder> [--name <name>]       — make a folder a project of Orca with its own Git
  task <project> <number> --agent <AI>   — a task in its own copy of the project and its own branch
  next --handoff <file>                  — go on with the work of this tab in a new one
  guard <project>                        — the guard: Orca will not remove a copy with unsaved work
  marks [--main 🏠] [--ready none] …     — show or change the signs; --reset — as chosen in the setup
  close-ready                            — the command /clpages: closes the tabs of this project that may be closed
  may-remove --worktree <selector>       — asked by the check of commands before a copy is removed. Changes nothing

Name of a tab: "001 · ⭐⏳ Site". First the sign of the main tab, then what the chat is doing.
⭐ main, ⏳ working, 🔔 waiting for the person, 🚨 working and waiting, ❌ may be closed. Each sign can be changed.
A tab the person has renamed is not touched any more.
Exit code: 0 — done, 1 — an error. The command hook (called by the program of the AI) always exits with 0 and says nothing.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

WINDOWS = os.name == "nt"
HOME = Path.home() / ".ai-rules-kit" / "orca-look"
NUMBER = re.compile(r"^(\d{3,}) · ")
CLOSED = "may be closed"
MARKS = {"main": "⭐", "busy": "⏳", "ask": "🔔", "both": "🚨", "ready": "", "closed": "❌"}  # empty — no sign, only for ready
MARK_NAMES = {"main": "main tab", "busy": "working", "ask": "waiting for an answer", "both": "working and waiting for an answer",
              "ready": "answer ready", "closed": CLOSED}
PICT = "[\u2190-\u2bff\u3030\u303d\u3297\u3299\U0001f000-\U0001faff]"
EMOJI = re.compile(f"(?:[\U0001f1e6-\U0001f1ff]{{2}}|{PICT}[\ufe0f\U0001f3fb-\U0001f3ff]?(?:\u200d{PICT}\ufe0f?)*)")
BUSY_FOR = {"turn": 6 * 3600, "helpers": 3 * 3600, "jobs": 3600}  # s: without new events ⏳ stays no longer
BUSY_AFTER = 5  # s: a short answer must not flicker
LAUNCHED = 4  # s: a first message sooner than this — a program opened the tab. Not more: a person has time to write a short one
RESUMED = 30  # s: the chat was opened again and ⏳ is older — the answer broke off together with Orca
EVENTS = {"SessionStart": None, "UserPromptSubmit": None, "Stop": None, "StopFailure": None, "Interrupt": None,
          "SessionEnd": None, "PreToolUse": "AskUserQuestion", "PostToolUse": "AskUserQuestion"}
# Tools an AI asks a question with. Codex has no StopFailure, in Antigravity an answer starts with PreInvocation.
QUESTIONS = ("AskUserQuestion", "request_user_input", "ask_question")
CODEX_EVENTS = {**{k: None for k in EVENTS if k != "StopFailure"}, "PreToolUse": "request_user_input", "PostToolUse": "request_user_input"}
AGY_NAME = "orca-look"  # our section in hooks.json of Antigravity
AGENTS = {"claude": "Claude", "codex": "Codex", "antigravity": "Antigravity", "gemini": "Gemini"}
IGNORE = ("# Kept out of Git: secrets and service files\n.env\n.env.*\n!.env.example\n*.key\n*.pem\n*.p12\n*.pfx\nid_rsa*\nid_ed25519*\n"
          "credentials*.json\nsecrets.*\n\nnode_modules/\n__pycache__/\n.venv/\n.DS_Store\nThumbs.db\ndesktop.ini\n")
START_TEXT = """# Starting project

A place for questions and new tasks. It is not a project: do not keep finished work here.

1. Ask a question or describe an idea in a new chat.
2. The idea becomes real work? Ask the AI: "Make a project of this". It gets its own folder and its own line on the left.
3. Ask for most of the work as a separate task: it has its own branch, the main copy does not change.
"""


class Problem(Exception):
    """The reason a command stopped, in words a person understands."""


# ── Files ────────────────────────────────────────────────────────────────

def patient(action, tries=40):
    """For a moment Windows does not let a file be read or replaced while another chat has it open."""
    for left in range(tries, 0, -1):
        try:
            return action()
        except PermissionError:
            if left == 1:
                raise
            time.sleep(0.05)


def write(path, text):
    """First next to it, then replace: the file is never left half written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".orca-look.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as out:  # for Python 3.9: its write_text has no choice of line ends
        out.write(text)
    if path.exists():
        shutil.copymode(path, tmp)
    patient(lambda: os.replace(tmp, path))


@contextlib.contextmanager
def locked(wait=300, name="lock", busy=None):
    """All tabs change one file in turn, or two would get the same number. wait is longer than the longest start."""
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / name, "a+b") as handle:
        end = time.time() + wait
        while True:
            try:
                handle.seek(0)
                if WINDOWS:
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > end:
                    raise Problem(busy or f"the state file has been in use for more than {wait} s") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            if WINDOWS:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def load():
    """An empty state only if there is no file. A broken file is an error: otherwise numbers would repeat."""
    path = HOME / "state.json"
    try:
        data = json.loads(patient(lambda: path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        data = {}
    except ValueError:
        raise Problem(f"the state file is broken: {path}") from None
    if not isinstance(data, dict):
        raise Problem(f"the state file is broken: {path}")
    for key, empty in (("on", False), ("start", ""), ("settings", []), ("commands", {}), ("old", []), ("spaces", {}), ("chats", {}), ("renamed", {}), ("marks", {}), ("main_at", {})):
        data.setdefault(key, empty)
    return data


def save(state):
    write(HOME / "state.json", json.dumps(state, ensure_ascii=False, indent=1))


def log(text):
    path = HOME / "log.txt"
    with contextlib.suppress(OSError):
        if path.exists() and path.stat().st_size > 200_000:
            os.replace(path, path.with_suffix(".old.txt"))
        with open(path, "a", encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


# ── Orca and Git ───────────────────────────────────────────────────────────

def run(argv, cwd=None, timeout=60):
    try:
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd, timeout=timeout,
                              stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    except FileNotFoundError:
        raise Problem(f"program or folder not found: {argv[0]}") from None
    except subprocess.TimeoutExpired:
        raise Problem(f"{Path(argv[0]).stem} {' '.join(argv[1:3])}: no answer in {timeout} s") from None


def orca(*args, cwd=None, timeout=60):
    exe = os.environ.get("ORCA_CLI_COMMAND") or shutil.which("orca")
    if not exe:
        raise Problem("the command orca is not found. Start the program from a chat in Orca")
    done = run([exe, *map(str, args), "--json"], cwd, timeout)
    try:
        data = json.loads(done.stdout)
    except ValueError:
        data = None
    if not isinstance(data, dict) or done.returncode or data.get("ok") is False:
        error = data.get("error") if isinstance(data, dict) else None
        why = error.get("message") if isinstance(error, dict) else None
        raise Problem(f"orca {' '.join(map(str, args[:2]))}: {why or (done.stderr or done.stdout).strip()[-300:] or 'no answer'}")
    return data.get("result") or {}


def git(folder, *args, ok=False):
    done = run(["git", "-C", str(folder), *args])
    if done.returncode and not ok:
        raise Problem(f"git {args[0]}: {(done.stderr or done.stdout).strip()[-300:]}")
    return done.stdout.strip() if not done.returncode else None


def tabs():
    return {a["orcaSessionId"]: a for a in orca("agent", "list").get("agents") or [] if a.get("orcaSessionId")}


def slashes(value):
    return str(value or "").replace("\\", "/").rstrip("/").lower()


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def workspace(folder):
    """The workspace of Orca in this folder or None."""
    for item in orca("worktree", "list", "--limit", 10000).get("worktrees") or []:
        if item.get("path") and same(item["path"], folder):
            return item
    return None


def only_git(here):
    """Orca never turns a folder added without Git into a Git project: the "copy" for a task would be the same folder."""
    if here and (orca("repo", "show", "--repo", "id:" + here["id"].split("::")[0]).get("repo") or {}).get("kind") == "folder":
        raise Problem("Orca opened this folder as an ordinary one, without Git, and does not change that itself. Nothing was changed. "
                      "Take another folder for the project. Or let the person remove this one from the list of projects in Orca, then repeat")


# ── Signs ────────────────────────────────────────────────────────────────

def check_marks(marks):
    """Every sign is one emoji, all different. Only "answer ready" may have no sign."""
    if not isinstance(marks, dict) or set(marks) - set(MARKS):
        raise Problem("signs: there is an unknown state")
    for key, value in marks.items():
        if not isinstance(value, str) or not (value == "" and key == "ready" or EMOJI.fullmatch(value)):
            raise Problem(f"the sign for \"{MARK_NAMES[key]}\" has to be one emoji, no letters or digits")
    full = {**MARKS, **marks}
    seen = {}
    for key, value in full.items():
        plain = value.replace("\ufe0f", "")
        if plain and plain in seen:
            raise Problem(f"the same sign {value} for \"{MARK_NAMES[seen[plain]]}\" and \"{MARK_NAMES[key]}\"")
        seen[plain] = key
    return full


def chosen_marks():
    """The installer puts marks.json next to the program: the choice made on the setup page. No file — the usual signs."""
    try:
        return check_marks(json.loads((Path(__file__).resolve().parent / "marks.json").read_text(encoding="utf-8")))
    except FileNotFoundError:
        return dict(MARKS)
    except (ValueError, OSError, Problem) as problem:  # signs are a convenience: a chat must not stay without a name because of them
        log(f"marks.json: {problem}")
        return dict(MARKS)


def marks_of(state):
    """The choice made on the page and over it what the person changed with the command marks."""
    chosen, own = chosen_marks(), dict(state["marks"])
    while own:
        try:
            return check_marks({**chosen, **own})
        except Problem as problem:  # a new choice on the page is the same as a sign set by the command: only that sign gives way
            page = {v.replace("\ufe0f", "") for k, v in chosen.items() if k not in own and v}
            clash = [k for k, v in own.items() if v.replace("\ufe0f", "") in page]
            log(f"marks: {problem}")
            own = {k: v for k, v in own.items() if k not in clash} if clash else {}
    return chosen


# ── Names of tabs ────────────────────────────────────────────────────────

def looks_busy(chat, now=None):
    return bool(chat.get("busy")) and (now or time.time()) - chat.get("busy_since", 0) >= BUSY_AFTER * 0.9


def title(chat, marks, now=None):
    """The name of a tab follows entirely from what is known about it."""
    if chat.get("closed"):
        return f"{chat['number']:03d} · {marks['closed']} {CLOSED}"
    busy, ask = looks_busy(chat, now), chat.get("ask")
    signs = (marks["main"] if chat.get("main") else "") + marks["both" if busy and ask else "ask" if ask else "busy" if busy else "ready"] * bool(ask or busy or chat.get("used"))
    return f"{chat['number']:03d} · {signs}{' ' if signs else ''}{chat['text']}"


def sync(state, sessions, agents=None):
    """Bring the names in line. A tab with a name we did not give is no longer ours."""
    failed, marks = [], marks_of(state)
    for session in sessions:
        chat = state["chats"].get(session)
        if not chat or chat.get("hands_off"):
            continue
        want = title(chat, marks)
        if want == chat.get("title") and not chat.get("pending"):
            continue
        try:
            agents = tabs() if agents is None else agents
            shown = (agents.get(session) or {}).get("title")
            if shown is not None and chat.get("title") and shown.strip() not in (chat["title"], chat.get("pending")):
                chat.update(hands_off=True, main=False)
                chat.pop("pending", None)
                save(state)
                continue
            chat["pending"] = want  # before the renaming: a failure halfway must not make the tab look renamed by the person
            save(state)
            orca("chat", "rename", "--session", session, "--name", want)
            chat["title"] = want
            chat.pop("pending", None)
            save(state)
        except Problem as problem:
            failed.append(str(problem))
            log(f"{session} {problem}")
    return failed


def add_chat(state, session, space, text, agents, main, agent, **more):
    """The next number in the workspace. A number stays taken even when its tab is closed."""
    space = slashes(space)
    seen = [int(m[1]) for m in (NUMBER.match(a.get("title") or "") for a in agents.values() if slashes(a.get("worktreeId")) == space) if m]
    number = max([state["spaces"].get(space, 0), *seen]) + 1
    state["spaces"][space] = number
    state["chats"][session] = {"space": space, "number": number, "text": text, "main": main, "agent": agent, "first": time.time(), "ids": [], **more}
    return state["chats"][session]


def has_main(state, space, agents):
    """Is the main tab still open? Orca does not list an empty tab, so for the first hour the record is trusted."""
    return any(c.get("main") and not c.get("hands_off") and c["space"] == slashes(space) and (s in agents or time.time() - c["first"] < 3600)
               for s, c in state["chats"].items())


def take_main(state, session, at):
    """The person wrote in this tab, so it is the main one now. -> the tabs that lost the sign."""
    chat = state["chats"][session]
    if chat.get("closed") or chat.get("hands_off") or at < state["main_at"].get(chat["space"], 0):
        return []
    # Codex and Antigravity report a tab only with its first message: it always looks quick
    if chat.get("agent", "claude") == "claude" and not chat.get("used") and at / 1e9 - chat["first"] < LAUNCHED:
        return []
    state["main_at"][chat["space"]] = at
    before = [s for s, c in state["chats"].items() if s != session and c["space"] == chat["space"] and c.get("main")]
    for other in before:
        state["chats"][other]["main"] = False
    chat["main"] = True
    return before


def name_new(state, session, claude_id, cwd, agent):
    """Give a number to a tab that was just opened."""
    agents = tabs()
    me = agents.get(session)
    if me:
        if me.get("kind") != "chat" or me.get("agent") != agent or NUMBER.match(me.get("title") or ""):
            return
        space, text, repo = me.get("worktreeId"), me.get("workspace"), me.get("repo")
    else:  # Orca does not list a chat without messages
        if orca("agent", "show", session).get("kind") != "chat":
            return
        here = orca("worktree", "current", cwd=cwd or None).get("worktree") or {}
        space, text, repo = here.get("id"), here.get("displayName"), None
    if not space:
        return
    if text in ("", None, "main", "master"):
        repo = repo or (orca("repo", "show", "--repo", "id:" + space.split("::")[0]).get("repo") or {}).get("displayName")
        text = repo or text or "chat"
    add_chat(state, session, space, text, agents, not has_main(state, space, agents), agent, ids=[claude_id] if claude_id else [])
    save(state)
    sync(state, [session], agents)


# ── Does the answer wait for the person ──────────────────────────────────────────

ACT = r"(?:(?:ответь|напиши|выбери|скажи|подтверди|нажми|закрой|открой|проверь|отправь)(?:те)?\b|please\s+(?:answer|reply|write|choose|pick|tell|confirm|press|click|close|open|check|send)\b|(?:reply|choose|pick|confirm|tell me|let me know)\s+(?:an?|the|one|your|which|what|whether|if|when|where|how|with)\b|reply\s+(?:yes\b|no\b|\d|[«“\x22'])|let me know[.!]?\s*$)"
# Words in the seven languages of the setup. A "###" heading with the sign of a request counts with other words too: the AI translates it.
NEED = re.compile(r"^(?:[^\w\n]*(?:\d+[.)]\s*)?(?:нужно от (?:тебя|вас)|needed from you|(?:потрібно|треба) від (?:тебе|вас)|(?:сенен|сізден) (?:керек|қажет)|von (?:dir|ihnen) (?:benötigt|gebraucht)|benötigt von (?:dir|ihnen)"
                  r"|(?:se )?necesit[oa] de (?:ti|usted)|(?:besoin|attendu) de (?:toi|vous))\b|### *(?:🔔|👉|🙋)[^\n]*$(?![\s\S]*^#{1,6} ))[\s:*]*", re.I | re.M)
# "No space on the disk: …" is a request. "No", "nothing" and the like mean "nothing" only when the phrase ends there.
NOTHING = re.compile(r"[\s*>«\"“\-–—\d.]*(?:$|(?:нет(?:\s+(?:вопросов|необходимости))?|(?:nothing|none)(?:\s+(?:else|more|to do|needed|required|is needed|is required|for now|right now|now|yet|at the moment|from you|at all))*|nichts(?:\s+(?:weiter|mehr|nötig))*|nada(?:\s+(?:más|por ahora))*|rien(?:\s+(?:de plus|pour l['’]instant))*"
                     r"|нічого(?:\s+(?:не\s+(?:потрібно|треба)|поки|зараз))*|ештеңе(?:\s+(?:керек|қажет)\s+емес)?)[ \t]*[*_\"”»]*[ \t]*(?:[.,;:!(—–\n✅👍🟢🎉]|-\s|$)|[^.?!\n]*\bничего(?:\s+не\s+(?:нужно|надо|требуется))?(?:\s+(?:пока|сейчас))?\s*(?:[.,;:!(—–]|$))", re.I)
# After "nothing": a request in a new phrase or with "but / only / except". "If you find it, send it" is not a request.
STILL = re.compile(rf"\?|^\W*(?:только|кроме|крім|окрім|except|besides|apart from|aside from|other than|außer|excepto|salvo|sauf|à part|just (?:say|answer|reply|confirm|write|tell|press|click))\b|(?:^|[.!:,;]\s+|\n[\s*\-\d.]*)(?:(?:но|только|but|only|just)\s+)+{ACT}|(?:^|[.!:]\s+|\n[\s*\-\d.]*){ACT}", re.I)
WAITS = re.compile(rf"\bжду\s+(?:от тебя|от вас|вас\b|ваш|тво|«)|\bжду[.!]?$|(?:\bI(?: am|['’]m| will|['’]ll)(?: (?:now|still))?\s+|(?:^|[.!?:]\s+|\n[\s*\-\d.]*))wait(?:ing)? for (?:you\b(?! to be)|your\s+(?:answer|reply|decision|choice|confirmation|approval|go-ahead|[«“\x22']?yes)\b)|(?:^|[.!?:]\s+|\n[\s*\-\d.]*){ACT}", re.I)


def asks(text):
    """A section "Needed from you", a question at the end, or "please answer / waiting for your…"."""
    text = re.sub(r"```.*?```", "", (text or "")[-6000:], flags=re.S).strip()  # a long answer must not hold up the chat
    if not text:
        return False
    sections = list(NEED.finditer(text))
    if sections:
        need = text[sections[-1].end():].strip()
        nothing = NOTHING.match(need)
        return not nothing or bool(STILL.search(need[max(nothing.end() - 1, 0):]))
    lines = [line for line in text.splitlines() if line.strip()]
    while len(lines) > 1 and re.match(r"\s*(?:[-*•]|\d+[.)])\s", lines[-1]):  # options listed under the question
        lines.pop()
    last = re.sub(r"\s*\([^()]*\)[\s.]*$", "", lines[-1])  # "A or B? (I advise A)"
    return last.rstrip(" *_`»\")").endswith("?") or bool(WAITS.search(text[-300:]))


def working(tasks):
    """Who works after the answer: helpers — helper agents, jobs — only commands and monitors (they may run for hours)."""
    kinds = {t.get("type") for t in tasks or [] if isinstance(t, dict)}
    return "off" if not kinds else "jobs" if kinds <= {"shell", "monitor"} else "helpers"


# The message is the command /clpages: as typed, as a link of Codex or as Claude Code records it.
# Words after it change nothing: the programs start the command with them too.
CLOSES = re.compile(r"\s*(?:<command-message>\s*/?|(?:<command-name>\s*|\[)?[/$])clpages(?![\w-])", re.I)


def flags(data):
    """-> (waits for the person, who works). None — leave as it is. The end of an answer only sets 🔔: a question may have been waiting before."""
    event = data.get("hook_event_name")
    if event in ("PreToolUse", "PostToolUse"):
        if data.get("tool_name") not in QUESTIONS:
            return None, None
        return (True, "off") if event == "PreToolUse" else (False, "turn")  # while a question is open the AI stands still
    if event == "Stop":
        return asks(data.get("last_assistant_message")) or None, working(data.get("background_tasks"))
    if event == "UserPromptSubmit":  # a service message (result of background work) is not an answer of the person
        own = re.sub(r"<(task\-notification|system-reminder)>.*?</\1>", "", str(data.get("prompt") or ""), flags=re.S).strip()
        return False if own else None, "turn"
    if event in ("Interrupt", "StopFailure", "SessionEnd"):
        return None, "off"
    return None, None


# ── Events of the AI programs ──────────────────────────────────────────────────

def from_antigravity(data):
    """An event of Antigravity in the words of Claude Code. None — not about the tab itself or not the start of an answer."""
    talk, name = data.get("conversationId"), data.get("hookEventName")
    if data.get("rootConversationId") not in (None, "", talk):  # a helper inside the chat
        return None
    out = {"session_id": talk, "cwd": data.get("cwd"), "hook_event_name": name}
    if name == "PreInvocation":  # before every call of the model; only the first one starts an answer
        if data.get("invocationNum") != 0:
            return None
        new = isinstance(data.get("initialNumSteps"), int) and data["initialNumSteps"] <= 1
        return {**out, "hook_event_name": "UserPromptSubmit", "prompt": data.get("lastUserInput"), "source": "startup" if new else None}
    if name in ("PreToolUse", "PostToolUse"):
        return {**out, "tool_name": (data.get("toolCall") or {}).get("name")}
    return {**out, "background_tasks": [] if data.get("fullyIdle", True) else [{"type": "subagent"}]} if name == "Stop" else None


def last_answer(session):
    """Antigravity does not pass the text of the answer: Orca knows it, but 1–3 s after the event."""
    for _ in range(12):
        found = orca("agent", "read", session, "--limit", 5)
        if found.get("state") != "working":
            said = [e for e in found.get("entries") or [] if e.get("kind") == "message"]
            return str(said[-1].get("text") or "") if said and said[-1].get("role") == "assistant" else ""
        time.sleep(0.5)
    return ""


def hook(agent="claude"):
    """Must not print: the output of a hook would get into the talk. Only Antigravity expects an empty answer. The text of messages goes no further than this function."""
    if agent == "antigravity":
        print("{}")
    try:
        session = os.environ.get("ORCA_AGENT_SESSION_ID")
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
        if agent == "antigravity":
            data = from_antigravity(data)
        if not session or not data or data.get("agent_id") or not load()["on"]:  # agent_id — a helper inside the chat
            return
        ask, busy = flags(data)
        if ask is None and busy is None and data.get("hook_event_name") != "SessionStart":
            return
        argv = [sys.executable, "-I", str(Path(__file__).resolve()), "event", "--session", session, "--at", str(time.time_ns()),
                "--claude-id", str(data.get("session_id") or ""), "--cwd", str(data.get("cwd") or ""), "--agent", agent]
        argv += ["--source", str(data["source"])] if data.get("source") else []
        own = named_early(session, data.get("prompt")) if agent == "antigravity" and data.get("source") == "startup" else None
        argv += [] if own is None else ["--own", "yes" if own else "no"]
        argv += ["--read"] if agent == "antigravity" and data["hook_event_name"] == "Stop" else []
        argv += [] if ask is None else ["--ask", "on" if ask else "off"]
        argv += ["--busy", busy] if busy else []
        argv += ["--closes"] if data["hook_event_name"] == "UserPromptSubmit" and CLOSES.match(str(data.get("prompt") or "")) else []
        how = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **how)
    except Exception as problem:  # the number is a convenience: the chat works whatever goes wrong
        log(f"hook: {type(problem).__name__}: {problem}")


def named_by_person(session, text=None, tries=8, timeout=60):
    """Codex and Antigravity report a tab with its first message, but the person may have named it before.
    Orca itself names a tab with the first words of the message. Another name is left alone. None — could not find out."""
    plain = lambda value: re.sub(r"[\W_]+", "", value or "").lower()
    for _ in range(tries):
        me = orca("agent", "list", timeout=timeout).get("agents") or []
        me = next((a for a in me if a.get("orcaSessionId") == session), None)
        first = text
        if me and first is None:
            first = next((e.get("text") for e in orca("agent", "read", session, "--limit", 100).get("entries") or [] if e.get("role") == "user"), None)
        if me and first is not None:
            shown = (me.get("title") or "").strip()
            return bool(shown) and not (plain(shown) and plain(first).startswith(plain(shown)))  # a name of one emoji is from the person too
        time.sleep(0.5)
    return None


def named_early(session, text):
    """For Antigravity the hook itself compares the name: after the answer Orca gives the tab a new name by its meaning.
    It is one short delay per chat. Failed — None, the event will compare it."""
    state = load()
    if session in state["chats"] or session in state["old"]:
        return None
    try:
        return named_by_person(session, str(text or ""), tries=3, timeout=2)
    except Problem as problem:
        log(f"{session} {problem}")
        return None


def known(session):
    """Another process records the start of the chat: a message or an answer may come before it."""
    for _ in range(40):
        state = load()
        if session in state["chats"] or session in state["old"] or not state["on"]:
            return
        time.sleep(0.25)


def stuck(state, agents, now):
    """After a failure of the model Codex does not report the end of the answer. Orca knows that the chat has stopped."""
    return [s for s, c in state["chats"].items() if c.get("busy") == "turn" and c.get("agent", "claude") != "claude"
            and now - c.get("busy_at", 0) / 1e9 >= BUSY_AFTER * 0.9 and (agents.get(s) or {}).get("state") == "done"]


def event(session, claude_id="", at=0, source=None, cwd="", ask=None, busy=None, agent="claude", read=False, own=None, closes=False):
    """Record an event and correct the name. An old event that comes late changes nothing. closes — the message was /clpages."""
    at = at or time.time_ns()
    if agent != "claude" and source != "startup":
        known(session)
    elif agent != "claude":
        with locked():
            state = load()
            new = state["on"] and session not in state["chats"] and session not in state["old"]
        if new and own is None:
            own = named_by_person(session)
        if new and own is not False:  # could not find out: left alone too
            log(f"{session} name left as it is: " + ("not given by Orca" if own else "Orca did not show the tab"))
            with locked():
                state = load()
                if session not in state["chats"]:
                    state["old"] = sorted({*state["old"], session})
                    save(state)
            return
    if read and session in load()["chats"]:
        try:
            ask = asks(last_answer(session)) or None
        except Problem as problem:  # no 🔔, but ⏳ has to go out
            log(f"{session} {problem}")
    with locked():
        state = load()
        if not state["on"] or session in state["old"]:
            return
        chat = state["chats"].get(session)
        if chat is None:
            if source == "startup":
                name_new(state, session, claude_id, cwd, agent)
            chat = state["chats"].get(session)
            if chat is None:
                return
        if chat.get("agent", "claude") != agent:  # another AI started by a command inside this tab
            return
        if claude_id and claude_id not in chat["ids"]:
            # Another talk: this tab going on, or a nested "claude -p" that inherited its number.
            # Antigravity does not say where a talk comes from: a nested one starts only while the tab itself works.
            if chat["ids"] and source in (None, "startup") and (agent != "antigravity" or chat.get("busy")):
                return
            chat["ids"] = [*chat["ids"], claude_id][-50:]
        if source == "resume" and chat.get("busy") and at - chat.get("busy_at", 0) > RESUMED * 1e9:
            busy = "off"  # Orca was closed in the middle of an answer: its end will not come
        # False — an answer or a message of the person. /clpages does not move the main sign: the main tab of before would be closed
        before = take_main(state, session, at) if ask is False and not closes else []
        if ask is not None and at >= chat.get("ask_at", 0):
            chat.update(ask=ask, ask_at=at)
        if busy and at >= chat.get("busy_at", 0):
            on = busy != "off"
            chat.pop("lost", None)
            chat["used"] = chat.get("used") or on
            since = chat.get("busy_since") if chat.get("busy") and on else at / 1e9
            chat.update(busy=busy if on else "", busy_at=at, busy_since=since, busy_until=at / 1e9 + BUSY_FOR.get(busy, 0))
        late = [s for s, c in state["chats"].items() if c.get("busy") and time.time() > c.get("busy_until", 0)]
        if any(c.get("busy") == "turn" and c.get("agent", "claude") != "claude" for s, c in state["chats"].items() if s != session):
            with contextlib.suppress(Problem):
                late += [s for s in stuck(state, tabs(), time.time()) if s != session]
        for other in late:
            if state["chats"][other]["busy"] in ("helpers", "jobs"):  # ⏳ goes out, but nobody said that the work has ended
                state["chats"][other]["lost"] = True
            state["chats"][other]["busy"] = ""
        save(state)
        sync(state, dict.fromkeys([session, *before, *late]))
        wait = busy and busy != "off" and not looks_busy(chat)
    if wait:
        time.sleep(BUSY_AFTER)
        with locked():
            state = load()
            chat = state["chats"].get(session) or {}
            if state["on"] and chat.get("busy_at") == at and chat.get("busy"):
                if agent != "claude":
                    with contextlib.suppress(Problem):
                        if stuck({"chats": {session: chat}}, tabs(), time.time()):
                            chat["busy"] = ""
                            save(state)
                sync(state, [session])


# ── Settings of the AI programs ────────────────────────────────────────────────

def settings_path():
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(os.path.realpath((Path(base) if base else Path.home() / ".claude") / "settings.json"))  # a link is not replaced by a file


def codex_path():
    base = os.environ.get("CODEX_HOME")
    return Path(os.path.realpath((Path(base) if base else Path.home() / ".codex") / "hooks.json"))


def agy_path():
    return Path(os.path.realpath(Path.home() / ".gemini" / "config" / "hooks.json"))


def of_agy(path):
    return Path(path) == agy_path() or Path(path).as_posix().endswith("/config/hooks.json")  # agy_path: the file may be a link


def targets():
    """Settings files of the programs on this computer: path -> what to add."""
    found = {settings_path(): with_hooks}
    if codex_path().parent.is_dir():
        found[codex_path()] = with_codex
    if any((Path.home() / ".gemini" / name).is_dir() for name in ("config", "antigravity-cli", "antigravity")):
        found[agy_path()] = with_agy
    return found


# The module folder removed without off: Python exits with code 2 when the file is missing, and for Claude Code that blocks the message.
IF_THERE = "import os,runpy,sys; sys.argv.pop(0); os.path.isfile(sys.argv[0]) and runpy.run_path(sys.argv[0], run_name='__main__')"


def command():
    """The program and a list args: Claude Code starts it without a shell, spaces and quotes in paths do no harm."""
    return {"type": "command", "command": Path(sys.executable).as_posix(),
            "args": ["-I", "-c", IF_THERE, Path(__file__).resolve().as_posix(), "hook"], "timeout": 10}


def text_command(agent, timeout=10):
    """The same in one line. In Windows Codex starts it in PowerShell, Antigravity in cmd: both understand this form."""
    argv = [Path(sys.executable).as_posix(), "-I", "-c", IF_THERE, Path(__file__).resolve().as_posix(), "hook", agent]
    line = 'cmd.exe --% /d /s /c "' + " ".join(f'"{a}"' for a in argv) + '"' if WINDOWS else shlex.join(argv)
    return {"type": "command", "command": line, "timeout": timeout}


def shell_line(argv):
    """A line for the shell. In Windows a path with a bracket, & or an apostrophe breaks it unless it is quoted."""
    return " ".join(f'"{a}"' if re.search(r"[^\w./:\-]", a) else a for a in argv) if WINDOWS else shlex.join(argv)


def ours(entry):
    return isinstance(entry, dict) and "orca_look.py" in f"{entry.get('command')} {entry.get('args')}"


def read_settings(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (ValueError, OSError) as problem:
        raise Problem(f"cannot read the settings, nothing is changed: {path} ({problem})") from None
    if of_agy(path) and isinstance(data, dict):  # sections with any names here, one is ours
        return data
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or not all(isinstance(v, list) for v in hooks.values()):
        raise Problem(f"the settings are built in an unfamiliar way, nothing is changed: {path}")
    return data


def without_hooks(data):
    """Remove only our entries. The others and the order stay."""
    hooks = {}
    for name, groups in data.get("hooks", {}).items():
        kept = []
        for group in groups:
            inner = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(inner, list) and any(map(ours, inner)):
                inner = [h for h in inner if not ours(h)]
                if not inner:
                    continue
                group = {**group, "hooks": inner}
            kept.append(group)
        if kept or not groups:
            hooks[name] = kept
    out = {**data, "hooks": hooks}
    if not hooks and data.get("hooks") != {}:  # there was no section or it held only our entries
        del out["hooks"]
    return out


def without_agy(data):
    return {k: v for k, v in data.items() if k != AGY_NAME}


def cleaner(path):
    return without_agy if of_agy(path) else without_hooks


def with_agy(data):
    ask = [{"matcher": "ask_question", "hooks": [text_command("antigravity")]}]
    return {**without_agy(data), AGY_NAME: {"PreInvocation": [text_command("antigravity")], "Stop": [text_command("antigravity")],
                                            "PreToolUse": ask, "PostToolUse": ask}}


def with_codex(data):  # Codex waits no longer than 3 s for the last two events
    return with_hooks(data, CODEX_EVENTS, lambda name: text_command("codex", 3 if name in ("Interrupt", "SessionEnd") else 10))


def with_hooks(data, events=EVENTS, entry=lambda name: command()):
    data = without_hooks(data)
    hooks = dict(data.get("hooks", {}))
    for name, matcher in events.items():
        group = {"hooks": [entry(name)]}
        hooks[name] = [*hooks.get(name, []), {"matcher": matcher, **group} if matcher else group]
    return {**data, "hooks": hooks}


def change_settings(path, change):
    old = read_settings(path)
    new = change(old)
    if new == old:
        return False
    if path.exists():
        copy = HOME / "backup" / f"{path.stem}-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}.json"
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, copy)
        print(f"Copy of the settings: {copy}")
    write(path, json.dumps(new, ensure_ascii=False, indent=2) + "\n")
    return True


# ── Closing tabs: /clpages ────────────────────────────────────────────────

# Orca has no command that closes a chat, so its own button is pressed. The name of the button in every language of Orca 1.4.
CLOSE_BUTTON = ("Close tab {}", "Закрыть вкладку {}", "Tab {} schließen", "Cerrar pestaña {}", "Fermer l'onglet {}", "Fechar aba {}", "{} sekmesini kapat",
                "タブ {} を閉じる", "{} 탭 닫기", "关闭选项卡 {}", "關閉分頁 {}")
# What Orca may write before the name of a tab that rests: "Done" or "Idle". Any other word there means the chat is not free.
RESTS = {"", "Done", "Idle", "Готово", "Бездействует", "Erledigt", "Inaktiv", "Completado", "Inactivo", "Terminé", "Inactif", "Concluído", "Ocioso",
         "Tamamlandı", "Boşta", "完了", "待機中", "완료", "유휴 상태", "完成", "空闲", "已完成", "閒置"}
SHOWS = 15  # s: so long Orca is given to show a tab or to take it away


class Stays(Exception):
    """Why a tab is left open."""


class Pressed(Exception):
    """The button was pressed and the tab is still there: the window is not as expected, no more tabs are touched."""


def family(space, trees):
    """This workspace and what grew out of it: for the main copy all copies of the project, for a copy only its own children."""
    space = slashes(space)
    here = next((t for t in trees if slashes(t.get("id")) == space), None)
    if not here:
        raise Problem("Orca did not show the workspace of this tab")
    found = {space}
    if here.get("isMainWorktree") and here.get("repoId"):
        found |= {slashes(t.get("id")) for t in trees if t.get("repoId") == here["repoId"]}
    while True:
        more = {slashes(t.get("id")) for t in trees if t.get("parentWorktreeId") and slashes(t["parentWorktreeId"]) in found} - found
        if not more:
            return found
        found |= more


def why_open(state, session, tab, mine=None):
    """The reason to leave a tab open or None. The record decides, not the sign in the name: signs can be changed."""
    chat = state["chats"].get(session)
    if session == mine:
        return "the command came from this tab"
    if not tab:
        return "Orca does not show it"
    if not chat or tab.get("kind") != "chat":
        return "the module does not know this tab"
    if chat.get("hands_off") or (tab.get("title") or "").strip() not in (chat.get("title"), chat.get("pending")):
        return "the person gave it a name"
    if chat.get("main"):
        return "it is the main tab"
    if chat.get("busy") or tab.get("state") == "working":
        return "work is going on in it"
    if chat.get("lost"):
        return "it is not known whether its background work has ended"
    if chat.get("ask"):
        return "it waits for an answer of the person"
    if tab.get("state") != "done":
        return f"its state is not clear ({tab.get('state') or 'Orca gives none'})"
    # Codex does not report helpers and commands that go on after the answer, Orca does not show them; other programs send no events
    if not chat.get("closed") and not (chat.get("used") and chat.get("agent", "claude") in ("claude", "antigravity")):
        return "it is not known whether its work is finished"
    return None


def close_button(tree, mark):
    """The number of the button in the window as Orca describes it. The tab line holds the name twice: its own and the one of the button."""
    rows = [m for m in (re.match(r"\s*(\d+) (.*\S)\s*$", line) for line in tree.splitlines()) if m and mark in m[2]]
    names = [label.format(mark) for label in CLOSE_BUTTON]
    found = [m[1] for m in rows if m[2].count(mark) == 1 and any(m[2].endswith(" " + name) for name in names)]
    lines = [m[2] for m in rows if m[2].count(mark) == 2 and any(m[2].endswith(" " + name) for name in names)]
    if not found or not lines:
        return None
    if len(found) != 1 or len(lines) != 1:
        raise Stays("Orca shows several buttons for it")
    doing = lines[0].split(mark)[0].partition(" ")[2].strip()  # "sortable Working 003 · …": the kind of the element, what the chat is doing
    if doing not in RESTS:
        raise Stays(f"Orca writes that it is not free: {doing}")
    return found[0]


def wait_for(check):
    end = time.time() + SHOWS
    while True:
        found = check()
        if found or time.time() > end:
            return found
        time.sleep(0.5)


def on_screen():
    window = next((w for w in orca("window", "list").get("windows") or [] if w.get("windowKey") == "main"), {})
    return ((window.get("view") or {}).get("activeWorkspace") or {}).get("workspaceKey")


def still_free(session, mine):
    """Everything is read again: a minute ago is not now. -> the workspace of the tab"""
    tab = tabs().get(session)
    why = why_open(load(), session, tab, mine)
    if why:
        raise Stays(why)
    said = orca("agent", "read", session, "--limit", 5)
    last = [e for e in said.get("entries") or [] if e.get("kind") == "message"]
    if said.get("state") == "working" or not last or last[-1].get("role") != "assistant":
        raise Stays("its last message is not an answer")
    if asks(str(last[-1].get("text") or "")):
        raise Stays("it waits for an answer of the person")
    return tab["worktreeId"]


def rename(session, want):
    """For the time of closing the tab has a name of its own: "001 · ❌ may be closed" is found in many workspaces. None — the name of before.
    A name the person gave in the meantime stays."""
    with locked():
        state = load()
        chat = state["chats"][session]
        if not want and not chat.get("pending"):  # another event has put the name right already
            return
        shown = (tabs().get(session) or {}).get("title")
        if shown is None:
            raise Problem("Orca does not show it")
        if shown.strip() not in (chat.get("title"), chat.get("pending")):
            chat.update(hands_off=True, main=False)
            chat.pop("pending", None)
            save(state)
            if want:
                raise Stays("the person gave it a name")
            return
        if want:
            chat["pending"] = want  # a failure halfway must not make the tab look renamed by the person
            save(state)
        orca("chat", "rename", "--session", session, "--name", want or title(chat, marks_of(state)))
        if not want:
            chat["title"] = title(chat, marks_of(state))
            chat.pop("pending", None)
            save(state)


def close_tab(session, mine, app):
    space, before = still_free(session, mine), on_screen()
    if not before:
        raise Stays("the window of Orca is not open")
    mark = f"{load()['chats'][session]['title']} · {session[:8]}"
    button = lambda: close_button(orca("computer", "get-app-state", "--app", app, "--no-screenshot", "--query", mark)["snapshot"]["treeText"], mark)
    gone = False
    try:
        rename(session, mark)
        if slashes(before) != slashes(space):
            orca("worktree", "activate", "--worktree", "id:" + space)
        if not wait_for(button):
            raise Stays("its button is not seen in the window of Orca")
        still_free(session, mine)
        number = button()  # the numbers of the elements change with every change in the window
        if not number:
            raise Stays("its button is not seen in the window of Orca")
        orca("computer", "click", "--app", app, "--element-index", number, "--no-screenshot")
        gone = wait_for(lambda: session not in tabs())
        if not gone:
            raise Pressed("the button was pressed, but the tab is still open")
    finally:
        if not gone:
            with contextlib.suppress(Problem, KeyError):
                rename(session, None)
        with contextlib.suppress(Problem):
            if slashes(before) != slashes(space) and slashes(on_screen()) == slashes(space):  # the person may have opened another one
                orca("worktree", "activate", "--worktree", "id:" + before)


def close_ready():
    mine = os.environ.get("ORCA_AGENT_SESSION_ID")
    if not mine:
        raise Problem("Nothing was closed: the command works only from a chat in Orca")
    if not load()["on"]:
        raise Problem("Nothing was closed: the look of Orca is off, so it is not known which tabs may be closed. To turn it on: on --start <folder>")
    with locked(1, "closing", "tabs are being closed by another chat already"):
        agents = tabs()
        if mine not in agents:
            raise Problem("Nothing was closed: Orca does not show this tab")
        pid = (orca("status").get("app") or {}).get("pid")
        if not pid:
            raise Problem("Nothing was closed: the window of Orca is not open")
        spaces = family(agents[mine]["worktreeId"], orca("worktree", "list", "--limit", 10000).get("worktrees") or [])
        closed, left, stop = [], [], None
        for session, tab in agents.items():
            if slashes(tab.get("worktreeId")) not in spaces:
                continue
            name = f"{tab.get('title') or '(no name)'} — {tab.get('workspace') or ''}"
            why = why_open(load(), session, tab, mine) or stop
            if not why:
                try:
                    close_tab(session, mine, f"pid:{pid}")
                    closed.append(name)
                    log(f"{session} closed by /clpages")
                    continue
                except Pressed as problem:
                    why, stop = str(problem), "not tried: the tab before it did not close"
                except (Stays, Problem, KeyError) as problem:
                    why = str(problem)
            left.append(f"{name}: {why}")
    print(f"Closed: {len(closed)}", *("  " + c for c in closed), f"Left open: {len(left)}", *("  " + t for t in left), sep="\n")
    if closed:
        print("The chats stay in the history. To open the last closed tab again: Ctrl+Shift+T in Orca, on a Mac Cmd+Shift+T.")


def may_remove(selector):
    """For command_guard: may an AI remove this workspace? Not while a protected tab is open in it."""
    if not load()["on"]:
        return
    space = slashes((orca("worktree", "show", "--worktree", selector).get("worktree") or {}).get("id"))
    if not space:
        raise Problem("Orca did not show this workspace")
    state = load()
    for session, tab in tabs().items():
        if slashes(tab.get("worktreeId")) == space:
            why = why_open(state, session, tab)
            if why:
                raise Problem(f"the tab \"{tab.get('title') or '(no name)'}\" is open there: {why}")


# The command for every program. Codex starts a skill with $clpages, Gemini CLI has a file of its own kind.
SKILL = """---
name: clpages
description: Closes the tabs of this project in Orca that may be closed. Starts only when the person writes /clpages or $clpages. Do not start it yourself.
disable-model-invocation: true
---
"""
SKILL_TEXT = """# /clpages
The command of the person is the consent, ask nothing more. A helper agent must not run it.
1. Run once, wait up to 10 minutes: `{line}`
2. Tell the person in their language: how many tabs were closed, how many were left and why each of them, how to open a closed one again.
3. An error or "the module is not there": say so and stop. Do not close tabs in another way.
"""


def command_files():
    """path -> text. Only for the programs that are on this computer."""
    text = SKILL_TEXT.format(line=shell_line([Path(sys.executable).as_posix(), "-I", Path(__file__).resolve().as_posix(), "close-ready"]))
    found = {}
    for path in targets():
        folder = path.parent / "skills" / "clpages" / "SKILL.md"  # Claude Code, Codex, ~/.gemini/config of Antigravity
        found[folder] = SKILL + text
    if shutil.which("gemini"):
        found[Path.home() / ".gemini" / "commands" / "clpages.toml"] = "description = \"Closes the tabs of Orca that may be closed\"\nprompt = '''\n" + text + "'''\n"
    return found


def print_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def our_command(state, path):
    """Is the file still as this module wrote it? One the person has changed is theirs."""
    try:
        return print_of(path.read_text(encoding="utf-8")) == state["commands"].get(str(path))
    except (OSError, UnicodeDecodeError):
        return False


def put_commands(state):
    for path, text in command_files().items():
        if path.exists() and not our_command(state, path):
            print(f"The command /clpages was not written, there is a file of the person: {path}")
            continue
        write(path, text)
        state["commands"][str(path)] = print_of(text)
        save(state)  # the next file may fail: this one has to stay known as ours


def take_commands(state):
    """Only the files this module made and the person did not change."""
    for name in list(state["commands"]):
        path = Path(name)
        if our_command(state, path):
            path.unlink()
            with contextlib.suppress(OSError):  # an empty folder of the command; with other files inside it stays
                if path.name == "SKILL.md":
                    path.parent.rmdir()
        elif path.exists():
            print(f"The command /clpages stays, the person has changed the file: {path}")
        del state["commands"][name]


# ── Commands ──────────────────────────────────────────────────────────────

def marks(changes, reset=False):
    """Show the signs or change them. Open tabs get the new ones at once, names given by the person stay."""
    failed = []
    with locked():
        state = load()
        if reset or changes:
            own = {**({} if reset else state["marks"]), **changes}  # only the person's own: the rest still comes from the page
            check_marks({**chosen_marks(), **own})
            state["marks"] = own
            save(state)
            if state["on"]:
                agents = tabs()
                failed = sync(state, [s for s in state["chats"] if s in agents], agents)
        now = marks_of(state)
    for key in [k for k, v in state["marks"].items() if now[k] != v]:
        print(f"The sign {state['marks'][key]} for \"{MARK_NAMES[key]}\" has no effect: on the setup page it is chosen for another state")
    for key, name in MARK_NAMES.items():
        print(f"{now[key] or '—'}  {name} (--{key})")
    if failed:
        raise Problem("the signs are saved, but not all names changed: " + "; ".join(dict.fromkeys(failed)))


def safe_folder(value, what="Folder"):
    folder = Path(os.path.abspath(os.path.expanduser(value)))
    if folder.exists() and not folder.is_dir():
        raise Problem(f"{what}: this is a file, not a folder: {folder}")
    if folder.parent == folder or same(folder, Path.home()):
        raise Problem(f"{what}: a whole disk or the home folder will not do, a separate folder is needed")
    return folder


def look():
    state = load()
    print(f"Look of Orca: {'on' if state['on'] else 'off'}")
    for path in targets():
        data = read_settings(path)
        print(f"Hooks in {path}: {'yes' if cleaner(path)(data) != data else 'no'}")
    if state["start"]:
        print(f"Starting project: {state['start']}")
    agents = tabs()
    for item in orca("worktree", "list", "--limit", 10000).get("worktrees") or []:
        print(f"\n{item.get('displayName') or '(no name)'} — {item.get('path')}")
        for session, agent in agents.items():
            if slashes(agent.get("worktreeId")) == slashes(item.get("id")):
                chat = state["chats"].get(session)
                mine = "" if chat and not chat.get("hands_off") else "  [name left as it is]"
                print(f"  {agent.get('title') or '(no name)'} · {agent.get('agent')}{mine}")
        for session, chat in state["chats"].items():
            if chat["space"] == slashes(item.get("id")) and session not in agents and not (chat.get("used") or chat.get("hands_off")):
                print(f"  {chat.get('title')} · no messages yet")


def on(start):
    folder = safe_folder(start, "Starting folder")
    files = targets()
    for path in files:
        read_settings(path)  # broken settings: stop before anything is changed
    with locked():
        state = load()
        agents = tabs()
        new = not folder.exists() or not any(folder.iterdir())
        folder.mkdir(parents=True, exist_ok=True)
        if new:
            write(folder / "README.md", START_TEXT)
        if not workspace(folder):
            orca("repo", "add", "--path", folder, "--kind", "folder")
        state["old"] = sorted(set(state["old"]) | {s for s in agents if s not in state["chats"]})  # on a repeat too: a new program was added
        state.update(on=True, start=str(folder), settings=sorted({*state["settings"], *map(str, files)}))
        save(state)  # before the settings: off has to know which file was changed
        changed = [path for path, change in files.items() if change_settings(path, change)]
        put_commands(state)
        save(state)
    print(f"Turned on. Starting project: {folder}")
    print("New chats of Claude, Codex and Antigravity in Orca will get numbers. Tabs that are open now do not change.")
    print("A tab of Codex or Antigravity gets its name after the first message.")
    print("The command /clpages closes the tabs that may be closed. In Codex it is $clpages. New chats know it.")
    if codex_path() in changed:
        print("IMPORTANT: Codex does not run new commands without the consent of the person. Let the person open codex in a terminal, type /hooks and approve the commands of orca_look. Until then tabs of Codex have no names.")


def off():
    failed = []
    with locked():
        state = load()
        for name in sorted({*state["settings"], *map(str, targets())}):
            try:
                if Path(name).exists() and change_settings(Path(name), cleaner(name)):
                    print(f"Hooks removed: {name}")
                state["settings"] = [s for s in state["settings"] if s != name]
            except (Problem, OSError) as problem:
                failed.append(str(problem))
        state["on"] = False
        try:
            take_commands(state)
        except OSError as problem:
            failed.append(str(problem))
        save(state)
        try:
            agents = tabs()
            for session, chat in list(state["chats"].items()):
                if chat.get("hands_off") or session in agents and (agents[session].get("title") or "").strip() not in (chat.get("title"), chat.get("pending")):
                    chat["hands_off"] = True
                if chat.get("hands_off") or session not in agents and chat.get("used"):  # the tab was closed long ago
                    chat["hands_off"] = True
                    continue
                try:
                    orca("chat", "rename", "--session", session, "--name", chat["text"])
                    chat["hands_off"] = True
                except Problem as problem:
                    if session in agents:  # a closed tab may be gone already
                        failed.append(str(problem))
                    else:
                        chat["hands_off"] = True
            for folder, name in list(state["renamed"].items()):
                here = workspace(folder)
                if here and here.get("displayName") == name:
                    orca("worktree", "set", "--worktree", "id:" + here["id"], "--display-name", "")
                del state["renamed"][folder]
        except Problem as problem:
            failed.append(str(problem))
        save(state)
    print("Turned off. Folders, branches and chats stay where they are.")
    if state["start"]:
        print(f"Only the person can remove the starting project \"{Path(state['start']).name}\" from Orca: Orca has no command for it.")
    if failed:
        raise Problem("not everything was put back, repeat off while Orca is open: " + "; ".join(dict.fromkeys(failed)))


def project(value, name=None):
    folder = safe_folder(value, "Project")
    if not folder.is_dir():
        raise Problem(f"Project: no such folder: {folder}")
    top = git(folder, "rev-parse", "--show-toplevel", ok=True)
    if not top and (folder / ".git").exists():
        raise Problem("Project: there is a Git here already, but it does not answer. Check it by hand: " + str(folder))
    if top and not same(top, folder):
        raise Problem(f"Project: the folder is inside another project: {top}")
    only_git(workspace(folder))
    with locked():
        state = load()
        if not top:
            git(folder, "init", "-b", "main")
            print("The Git of the project is made.")
        if git(folder, "rev-parse", "--verify", "-q", "HEAD", ok=True) is None:
            if not (folder / ".gitignore").exists():
                write(folder / ".gitignore", IGNORE)
            git(folder, "add", "--", ".gitignore")
            who = [] if git(folder, "config", "user.email", ok=True) else ["-c", "user.name=Orca", "-c", "user.email=orca@localhost"]
            git(folder, *who, "commit", "-m", "Start of the project", "--", ".gitignore")
            print("Only the file .gitignore is saved in Git. Save the other files yourself after you have checked the list: a task sees only what is in Git.")
        here = workspace(folder)
        if not here:
            orca("repo", "add", "--path", folder)
            here = workspace(folder)
        if not here:
            raise Problem("Orca did not show the new project. Open it in Orca by hand")
        want = name or folder.name
        if here.get("displayName") != want and here.get("displayNameMode") in (None, "automatic"):
            state["renamed"][str(folder)] = want
            save(state)
            orca("worktree", "set", "--worktree", "id:" + here["id"], "--display-name", want)
        elif here.get("displayName") != want:
            print(f"The person gave the name \"{here['displayName']}\", it stays.")
    print(f"Project in Orca: {folder}")


def session_of(result):
    launch = result.get("launch") if isinstance(result.get("launch"), dict) else result
    session = (launch.get("outcome") or {}).get("sessionId")
    if not session:
        raise Problem("the agent is started, but Orca did not open it as a chat: the tab has no number")
    return session


def task(value, number, agent, prompt=None):
    if not re.fullmatch(r"\d{1,6}(?:\.\d{1,3})?[^\W\d_]?", number, re.I):
        raise Problem("The number of a task is a number, for example 702 or 702.1")
    folder = safe_folder(value, "Project")
    here = workspace(folder)
    if not here or git(folder, "rev-parse", "--verify", "-q", "HEAD", ok=True) is None:
        raise Problem("This is not a project of Orca with Git yet. First the command project")
    only_git(here)
    changed = git(folder, "status", "--porcelain", ok=True)
    if changed:
        print(f"ATTENTION: files of the project not saved in Git: {len(changed.splitlines())}. The task will not see them.")
    label = AGENTS.get(agent, agent)
    if prompt:
        prompt += (f"\n\nYou work in a copy of the project. The main copy is {folder}. "
                   "A file that is not in your copy because Git does not hold it: read it there by its full path. Change nothing in the main copy.")
    slug = re.sub(r"[^a-z0-9]+", "-", f"job-{number}-{agent}".lower()).strip("-") + time.strftime("-%Y-%m-%d-%H%M%S")
    with locked():
        state = load()
        made = orca("worktree", "create", "--repo", "id:" + here["id"].split("::")[0], "--parent-worktree", "id:" + here["id"], "--name", slug, "--branch", slug, "--agent", agent,
                    "--surface", "chat", *(["--prompt", prompt] if prompt else []), timeout=120)
        tree = made.get("worktree") or {}
        print(f"Copy of the project: {tree.get('path')}\nBranch: {slug}")
        failed = []
        try:
            session = session_of(made)  # the agent works already: first the record, then the names
            add_chat(state, session, tree.get("id"), f"Task {number}", {}, True, agent)
            save(state)
            failed = sync(state, [session])
        except Problem as problem:
            failed.append(str(problem))
        try:
            if tree.get("id"):
                orca("worktree", "set", "--worktree", "id:" + tree["id"], "--display-name", f"Task {number} · {label}")
        except Problem as problem:
            failed.append(str(problem))
    if failed:
        raise Problem("the task is started already, do not start it again. Not everything worked: " + "; ".join(failed))
    print(f"Task {number} · {label} is started.")


def following(handoff, agent=None):
    mine = os.environ.get("ORCA_AGENT_SESSION_ID")
    if not mine:
        raise Problem("The command next works only from a chat in Orca")
    note = Path(os.path.abspath(handoff))
    if not note.is_file() or not note.read_text(encoding="utf-8", errors="replace").strip():
        raise Problem(f"There is no handoff file or it is empty: {note}")
    with locked():
        state = load()
        agents = tabs()
        me = agents.get(mine)
        if not me or me.get("kind") != "chat":
            raise Problem("This tab is not in the list of chats in Orca")
        old, space = state["chats"].get(mine), me["worktreeId"]
        if old and old.get("closed"):
            raise Problem("This tab has handed over its work already")
        text = old["text"] if old else me.get("workspace")
        if text in ("", None, "main", "master"):
            text = me.get("repo") or text or "chat"
        agent = agent or me.get("agent") or "claude"
        made = orca("agent", "launch", "--agent", agent, "--worktree", "id:" + space, "--surface", "chat",
                    "--focus", "--prompt", f"You go on with the work of another chat. Answer the person in their language. Read the handoff file and go on from where it stopped: {note}", timeout=120)
        session = session_of(made)
        for chat in state["chats"].values():
            if chat["space"] == slashes(space):
                chat["main"] = False
        add_chat(state, session, space, text, agents, True, agent)
        if old:
            old["closed"] = True
        save(state)
        failed = sync(state, [session, *(s for s, c in state["chats"].items() if c["space"] == slashes(space) and s != session and s in agents)], agents)
    print(f"The work is handed over to the tab \"{state['chats'][session].get('title') or 'no number'}\".")
    if not old or old.get("hands_off"):
        print("The name of the old tab did not change: this program did not give it.")
    if failed:
        raise Problem("the work is handed over, but not all names changed: " + "; ".join(failed))


def guard(value):
    folder = safe_folder(value, "Project")
    top = git(folder, "rev-parse", "--show-toplevel", ok=True) if folder.is_dir() else None
    if not top or not same(top, folder):
        raise Problem("The main folder of a project with Git is needed")
    path = folder / "orca.yaml"
    argv = [Path(sys.executable).as_posix(), "-I", (Path(__file__).resolve().parent / "archive_guard.py").as_posix()]
    line = shell_line(argv)
    text = "\n".join(("scripts:", "  archive: |", "    " + line, ""))
    if path.exists():
        if "archive_guard.py" in path.read_text(encoding="utf-8", errors="replace"):
            print("The guard is there already.")
            return
        raise Problem(f"The file exists and is not changed: {path}. Add this to it by hand:\n{text}")
    write(path, text)
    print(f"Made: {path}. It is not saved in Git: it holds a path of this computer.")
    print("Before the first run Orca asks the person whether to trust this file. Without consent the guard does not work.")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("look")
    sub.add_parser("on").add_argument("--start", required=True)
    sub.add_parser("off")
    sub.add_parser("close-ready")
    sub.add_parser("may-remove").add_argument("--worktree", required=True)
    p = sub.add_parser("project")
    p.add_argument("folder")
    p.add_argument("--name")
    p = sub.add_parser("task")
    p.add_argument("folder")
    p.add_argument("number")
    p.add_argument("--agent", required=True)
    p.add_argument("--prompt")
    p = sub.add_parser("next")
    p.add_argument("--handoff", required=True)
    p.add_argument("--agent")
    sub.add_parser("guard").add_argument("folder")
    p = sub.add_parser("marks")
    p.add_argument("--reset", action="store_true")
    for key, name in MARK_NAMES.items():
        p.add_argument("--" + key, metavar="SIGN", help=name + (". none — no sign" if key == "ready" else ""))
    sub.add_parser("hook").add_argument("agent", nargs="?", default="claude", choices=("claude", "codex", "antigravity"))
    p = sub.add_parser("event")
    p.add_argument("--session", required=True)
    p.add_argument("--claude-id", default="")
    p.add_argument("--at", type=int, default=0)
    p.add_argument("--source")
    p.add_argument("--cwd", default="")
    p.add_argument("--ask", choices=("on", "off"))
    p.add_argument("--busy", choices=(*BUSY_FOR, "off"))
    p.add_argument("--agent", default="claude")
    p.add_argument("--read", action="store_true")
    p.add_argument("--own", choices=("yes", "no"))
    p.add_argument("--closes", action="store_true")
    a = parser.parse_args(argv)
    if a.mode == "hook":
        hook(a.agent)
        return 0
    try:
        if a.mode == "look":
            look()
        elif a.mode == "on":
            on(a.start)
        elif a.mode == "off":
            off()
        elif a.mode == "close-ready":
            close_ready()
        elif a.mode == "may-remove":
            may_remove(a.worktree)
        elif a.mode == "project":
            project(a.folder, a.name)
        elif a.mode == "task":
            task(a.folder, a.number, a.agent, a.prompt)
        elif a.mode == "next":
            following(a.handoff, a.agent)
        elif a.mode == "guard":
            guard(a.folder)
        elif a.mode == "marks":
            marks({k: "" if k == "ready" and getattr(a, k) == "none" else getattr(a, k) for k in MARKS if getattr(a, k) is not None}, a.reset)
        else:
            event(a.session, a.claude_id, a.at, a.source, a.cwd, a.ask and a.ask == "on", a.busy, a.agent, a.read, a.own and a.own == "yes", a.closes)
        return 0
    except (Problem, OSError) as problem:
        print(f"Error: {problem}", file=sys.stderr)
        log(f"{a.mode}: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
