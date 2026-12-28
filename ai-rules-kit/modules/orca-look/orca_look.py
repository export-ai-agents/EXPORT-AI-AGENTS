"""Оформление Orca: номера и знаки вкладок, проекты со своим именем, задачи в своих ветках.

  look                                   — показать, как сейчас. Ничего не меняет
  on --start <папка>                     — включить: стартовый проект и номера новых вкладок Claude
  off                                    — выключить и вернуть имена
  project <папка> [--name <имя>]         — сделать папку проектом Orca со своим Git
  task <проект> <номер> --agent <ИИ>     — задача в своей копии проекта и своей ветке
  next --handoff <файл>                  — продолжить работу этой вкладки в новой
  guard <проект>                         — сторож: Orca не удалит копию с несохранённой работой
  marks [--main 🏠] [--ready none] …     — показать или сменить знаки; --reset — как выбрано при настройке

Имя вкладки: «001 · ⭐⏳ Сайт». Сначала знак главной вкладки, за ним — что сейчас с чатом.
⭐ главная, ⏳ работает, 🔔 ждёт человека, 🚨 работает и ждёт, ❌ можно закрыть. Каждый знак можно сменить.
Вкладку, которую переименовал человек, программа больше не трогает.
Код выхода: 0 — готово, 1 — ошибка. Команда hook (её вызывает Claude Code) всегда выходит с 0 и молчит.
"""
import argparse
import contextlib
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
CLOSED = "можно закрыть"
MARKS = {"main": "⭐", "busy": "⏳", "ask": "🔔", "both": "🚨", "ready": "", "closed": "❌"}  # пусто — без знака, только у ready
MARK_NAMES = {"main": "главная вкладка", "busy": "работает", "ask": "ждёт ответа", "both": "работает и ждёт ответа",
              "ready": "ответ готов", "closed": CLOSED}
PICT = "[\u2190-\u2bff\u3030\u303d\u3297\u3299\U0001f000-\U0001faff]"
EMOJI = re.compile(f"(?:[\U0001f1e6-\U0001f1ff]{{2}}|{PICT}[\ufe0f\U0001f3fb-\U0001f3ff]?(?:\u200d{PICT}\ufe0f?)*)")
BUSY_FOR = {"turn": 6 * 3600, "helpers": 3 * 3600, "jobs": 3600}  # с: дольше ⏳ без новых событий не висит
BUSY_AFTER = 5  # с: короткий ответ не должен мигать
LAUNCHED = 4  # с: первое сообщение раньше — вкладку открыла программа. Больше нельзя: человек успевает написать короткое
RESUMED = 30  # с: чат открыли снова, а ⏳ старше — ответ оборвался вместе с Orca
EVENTS = {"SessionStart": None, "UserPromptSubmit": None, "Stop": None, "StopFailure": None, "Interrupt": None,
          "SessionEnd": None, "PreToolUse": "AskUserQuestion", "PostToolUse": "AskUserQuestion"}
AGENTS = {"claude": "Claude", "codex": "Codex", "antigravity": "Antigravity", "gemini": "Gemini"}
IGNORE = ("# Не попадает в Git: секреты и служебные файлы\n.env\n.env.*\n!.env.example\n*.key\n*.pem\n*.p12\n*.pfx\nid_rsa*\nid_ed25519*\n"
          "credentials*.json\nsecrets.*\n\nnode_modules/\n__pycache__/\n.venv/\n.DS_Store\nThumbs.db\ndesktop.ini\n")
START_TEXT = """# Стартовый проект

Место для вопросов и новых задач. Это не проект: готовую работу здесь не храните.

1. Задайте вопрос или опишите идею в новом чате.
2. Из идеи получается работа — попросите ИИ: «Сделай из этого проект». У него будет своя папка и своя строка слева.
3. Большую часть работы попросите сделать отдельной задачей: у неё своя ветка, основная копия не меняется.
"""


class Problem(Exception):
    """Понятная человеку причина, почему команда остановилась."""


# ── Файлы ────────────────────────────────────────────────────────────────

def patient(action, tries=40):
    """Windows на миг не даёт прочитать или заменить файл, который открыт у соседнего чата."""
    for left in range(tries, 0, -1):
        try:
            return action()
        except PermissionError:
            if left == 1:
                raise
            time.sleep(0.05)


def write(path, text):
    """Сначала рядом, потом замена: файл не останется записанным наполовину."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".orca-look.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as out:  # с Python 3.9: у write_text там нет выбора конца строк
        out.write(text)
    if path.exists():
        shutil.copymode(path, tmp)
    patient(lambda: os.replace(tmp, path))


@contextlib.contextmanager
def locked(wait=300):
    """Все вкладки меняют один файл по очереди: иначе две получат один номер. wait больше самого долгого запуска."""
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / "lock", "a+b") as handle:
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
                    raise Problem(f"файл состояния занят дольше {wait} с") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            if WINDOWS:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def load():
    """Пустое состояние — только если файла нет. Испорченный файл — ошибка: иначе номера повторились бы."""
    path = HOME / "state.json"
    try:
        data = json.loads(patient(lambda: path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        data = {}
    except ValueError:
        raise Problem(f"файл состояния испорчен: {path}") from None
    if not isinstance(data, dict):
        raise Problem(f"файл состояния испорчен: {path}")
    for key, empty in (("on", False), ("start", ""), ("settings", []), ("old", []), ("spaces", {}), ("chats", {}), ("renamed", {}), ("marks", {}), ("main_at", {})):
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


# ── Orca и Git ───────────────────────────────────────────────────────────

def run(argv, cwd=None, timeout=60):
    try:
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd, timeout=timeout,
                              stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    except FileNotFoundError:
        raise Problem(f"не найдена программа или папка: {argv[0]}") from None
    except subprocess.TimeoutExpired:
        raise Problem(f"{Path(argv[0]).stem} {' '.join(argv[1:3])}: нет ответа за {timeout} с") from None


def orca(*args, cwd=None, timeout=60):
    exe = os.environ.get("ORCA_CLI_COMMAND") or shutil.which("orca")
    if not exe:
        raise Problem("не найдена команда orca. Запусти программу из чата Orca")
    done = run([exe, *map(str, args), "--json"], cwd, timeout)
    try:
        data = json.loads(done.stdout)
    except ValueError:
        data = None
    if not isinstance(data, dict) or done.returncode or data.get("ok") is False:
        error = data.get("error") if isinstance(data, dict) else None
        why = error.get("message") if isinstance(error, dict) else None
        raise Problem(f"orca {' '.join(map(str, args[:2]))}: {why or (done.stderr or done.stdout).strip()[-300:] or 'нет ответа'}")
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
    """Рабочее пространство Orca в этой папке или None."""
    for item in orca("worktree", "list", "--limit", 10000).get("worktrees") or []:
        if item.get("path") and same(item["path"], folder):
            return item
    return None


def only_git(here):
    """Папку, добавленную без Git, Orca в Git-проект не переводит: «копия» задачи оказалась бы той же самой папкой."""
    if here and (orca("repo", "show", "--repo", "id:" + here["id"].split("::")[0]).get("repo") or {}).get("kind") == "folder":
        raise Problem("Orca открыла эту папку как обычную, без Git, и сама это не меняет. Ничего не изменено. "
                      "Возьми для проекта другую папку. Или пусть человек уберёт эту из списка проектов Orca, потом повтори")


# ── Знаки ────────────────────────────────────────────────────────────────

def check_marks(marks):
    """Каждый знак — один смайлик, все разные. Без знака может быть только «ответ готов»."""
    if not isinstance(marks, dict) or set(marks) - set(MARKS):
        raise Problem("знаки: есть незнакомое состояние")
    for key, value in marks.items():
        if not isinstance(value, str) or not (value == "" and key == "ready" or EMOJI.fullmatch(value)):
            raise Problem(f"знак «{MARK_NAMES[key]}»: нужен один смайлик, без букв и цифр")
    full = {**MARKS, **marks}
    seen = {}
    for key, value in full.items():
        plain = value.replace("\ufe0f", "")
        if plain and plain in seen:
            raise Problem(f"один и тот же знак {value} у «{MARK_NAMES[seen[plain]]}» и «{MARK_NAMES[key]}»")
        seen[plain] = key
    return full


def chosen_marks():
    """marks.json рядом с программой кладёт установщик: это выбор на странице настройки. Нет файла — обычные знаки."""
    try:
        return check_marks(json.loads((Path(__file__).resolve().parent / "marks.json").read_text(encoding="utf-8")))
    except FileNotFoundError:
        return dict(MARKS)
    except (ValueError, OSError, Problem) as problem:  # знаки — удобство: из-за них чат не должен остаться без имени
        log(f"marks.json: {problem}")
        return dict(MARKS)


def marks_of(state):
    """Выбор на странице и поверх него то, что человек сменил командой marks."""
    chosen, own = chosen_marks(), dict(state["marks"])
    while own:
        try:
            return check_marks({**chosen, **own})
        except Problem as problem:  # новый выбор на странице совпал со знаком из команды: уступает только этот знак
            page = {v.replace("\ufe0f", "") for k, v in chosen.items() if k not in own and v}
            clash = [k for k, v in own.items() if v.replace("\ufe0f", "") in page]
            log(f"marks: {problem}")
            own = {k: v for k, v in own.items() if k not in clash} if clash else {}
    return chosen


# ── Имена вкладок ────────────────────────────────────────────────────────

def looks_busy(chat, now=None):
    return bool(chat.get("busy")) and (now or time.time()) - chat.get("busy_since", 0) >= BUSY_AFTER * 0.9


def title(chat, marks, now=None):
    """Имя вкладки целиком следует из того, что о ней известно."""
    if chat.get("closed"):
        return f"{chat['number']:03d} · {marks['closed']} {CLOSED}"
    busy, ask = looks_busy(chat, now), chat.get("ask")
    signs = (marks["main"] if chat.get("main") else "") + marks["both" if busy and ask else "ask" if ask else "busy" if busy else "ready"] * bool(ask or busy or chat.get("used"))
    return f"{chat['number']:03d} · {signs}{' ' if signs else ''}{chat['text']}"


def sync(state, sessions, agents=None):
    """Привести имена в соответствие. Вкладка с чужим именем больше не наша."""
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
            chat["pending"] = want  # до переименования: сбой посередине не должен сделать вкладку чужой
            save(state)
            orca("chat", "rename", "--session", session, "--name", want)
            chat["title"] = want
            chat.pop("pending", None)
            save(state)
        except Problem as problem:
            failed.append(str(problem))
            log(f"{session} {problem}")
    return failed


def add_chat(state, session, space, text, agents, main, **more):
    """Следующий номер в пространстве. Номер занят, даже если вкладку закрыли."""
    space = slashes(space)
    seen = [int(m[1]) for m in (NUMBER.match(a.get("title") or "") for a in agents.values() if slashes(a.get("worktreeId")) == space) if m]
    number = max([state["spaces"].get(space, 0), *seen]) + 1
    state["spaces"][space] = number
    state["chats"][session] = {"space": space, "number": number, "text": text, "main": main, "first": time.time(), "ids": [], **more}
    return state["chats"][session]


def has_main(state, space, agents):
    """Главная вкладка ещё открыта? Пустой вкладки в списке Orca нет, поэтому первый час верим записи."""
    return any(c.get("main") and not c.get("hands_off") and c["space"] == slashes(space) and (s in agents or time.time() - c["first"] < 3600)
               for s, c in state["chats"].items())


def take_main(state, session, at):
    """Человек написал в этой вкладке — теперь она главная. -> вкладки, у которых знак снят."""
    chat = state["chats"][session]
    if chat.get("closed") or chat.get("hands_off") or at < state["main_at"].get(chat["space"], 0):
        return []
    if not chat.get("used") and at / 1e9 - chat["first"] < LAUNCHED:
        return []
    state["main_at"][chat["space"]] = at
    before = [s for s, c in state["chats"].items() if s != session and c["space"] == chat["space"] and c.get("main")]
    for other in before:
        state["chats"][other]["main"] = False
    chat["main"] = True
    return before


def name_new(state, session, claude_id, cwd):
    """Дать номер вкладке, которую только что открыли."""
    agents = tabs()
    me = agents.get(session)
    if me:
        if me.get("kind") != "chat" or me.get("agent") != "claude" or NUMBER.match(me.get("title") or ""):
            return
        space, text, repo = me.get("worktreeId"), me.get("workspace"), me.get("repo")
    else:  # пока в чате нет сообщений, Orca не показывает его в списке
        if orca("agent", "show", session).get("kind") != "chat":
            return
        here = orca("worktree", "current", cwd=cwd or None).get("worktree") or {}
        space, text, repo = here.get("id"), here.get("displayName"), None
    if not space:
        return
    if text in ("", None, "main", "master"):
        repo = repo or (orca("repo", "show", "--repo", "id:" + space.split("::")[0]).get("repo") or {}).get("displayName")
        text = repo or text or "чат"
    add_chat(state, session, space, text, agents, not has_main(state, space, agents), ids=[claude_id] if claude_id else [])
    save(state)
    sync(state, [session], agents)


# ── Ждёт ли ответ слов человека ──────────────────────────────────────────

ACT = r"(?:(?:ответь|напиши|выбери|скажи|подтверди|нажми|закрой|открой|проверь|отправь)(?:те)?\b|please\s+(?:answer|reply|write|choose|pick|tell|confirm|press|click|close|open|check|send)\b|(?:reply|choose|pick|confirm|tell me|let me know)\s+(?:an?|the|one|your|which|what|whether|if|when|where|how|with)\b|reply\s+(?:yes\b|no\b|\d|[«“\x22'])|let me know[.!]?\s*$)"
NEED = re.compile(r"^[ \t>#*\d.\-]*(?:нужно от (?:тебя|вас)|needed from you)\b[\s:*]*", re.I | re.M)
NOTHING = re.compile(r"[\s*\-–—\d.]*(?:$|нет\b|(?:[—–-]\s*)?[\"“]?(?:nothing|none)\b(?!\s+(?:but|except))|[^.?!\n]*\bничего(?:\s+не\s+(?:нужно|надо|требуется))?(?:\s+(?:пока|сейчас))?\s*(?:[.,;:!(—–]|$))", re.I)
# После «ничего»: просьба новой фразой или через «но / только / кроме». «Если найдёшь, пришли» — не просьба.
STILL = re.compile(rf"\?|^\W*(?:только|кроме)\b|(?:^|[.!:,;]\s+|\n[\s*\-\d.]*)(?:(?:но|только|but|only|just)\s+)+{ACT}|(?:^|[.!:]\s+|\n[\s*\-\d.]*){ACT}", re.I)
WAITS = re.compile(rf"\bжду\s+(?:от тебя|от вас|вас\b|ваш|тво|«)|\bжду[.!]?$|(?:\bI(?: am|['’]m| will|['’]ll)(?: (?:now|still))?\s+|(?:^|[.!?:]\s+|\n[\s*\-\d.]*))wait(?:ing)? for (?:you\b(?! to be)|your\s+(?:answer|reply|decision|choice|confirmation|approval|go-ahead|[«“\x22']?yes)\b)|(?:^|[.!?:]\s+|\n[\s*\-\d.]*){ACT}", re.I)


def asks(text):
    """Раздел «Нужно от тебя / от вас», вопрос в конце или «ответьте / жду ваш…»."""
    text = re.sub(r"```.*?```", "", (text or "")[-6000:], flags=re.S).strip()  # длинный ответ не должен задержать чат
    if not text:
        return False
    sections = list(NEED.finditer(text))
    if sections:
        need = text[sections[-1].end():].strip()
        nothing = NOTHING.match(need)
        return not nothing or bool(STILL.search(need[max(nothing.end() - 1, 0):]))
    lines = [line for line in text.splitlines() if line.strip()]
    while len(lines) > 1 and re.match(r"\s*(?:[-*•]|\d+[.)])\s", lines[-1]):  # варианты списком под вопросом
        lines.pop()
    last = re.sub(r"\s*\([^()]*\)[\s.]*$", "", lines[-1])  # «А или Б? (советую А)»
    return last.rstrip(" *_`»\")").endswith("?") or bool(WAITS.search(text[-300:]))


def working(tasks):
    """Кто работает после ответа: helpers — помощники, jobs — только команды и наблюдатели (могут идти часами)."""
    kinds = {t.get("type") for t in tasks or [] if isinstance(t, dict)}
    return "off" if not kinds else "jobs" if kinds <= {"shell", "monitor"} else "helpers"


def flags(data):
    """-> (ждёт человека, кто работает). None — не менять. Конец ответа 🔔 только ставит: вопрос мог ждать раньше."""
    event = data.get("hook_event_name")
    if event in ("PreToolUse", "PostToolUse"):
        if data.get("tool_name") != "AskUserQuestion":
            return None, None
        return (True, "off") if event == "PreToolUse" else (False, "turn")  # пока висит вопрос, ИИ стоит
    if event == "Stop":
        return asks(data.get("last_assistant_message")) or None, working(data.get("background_tasks"))
    if event == "UserPromptSubmit":  # служебное сообщение (итог фоновой работы) — не ответ человека
        own = re.sub(r"<(task\-notification|system-reminder)>.*?</\1>", "", str(data.get("prompt") or ""), flags=re.S).strip()
        return False if own else None, "turn"
    if event in ("Interrupt", "StopFailure", "SessionEnd"):
        return None, "off"
    return None, None


# ── События Claude Code ──────────────────────────────────────────────────

def hook():
    """Печатать нельзя: вывод хука попал бы в разговор. Текст сообщений дальше этой функции не идёт."""
    try:
        session = os.environ.get("ORCA_AGENT_SESSION_ID")
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
        if not session or data.get("agent_id") or not load()["on"]:  # agent_id — помощник внутри чата
            return
        ask, busy = flags(data)
        if ask is None and busy is None and data.get("hook_event_name") != "SessionStart":
            return
        argv = [sys.executable, "-I", str(Path(__file__).resolve()), "event", "--session", session, "--at", str(time.time_ns()),
                "--claude-id", str(data.get("session_id") or ""), "--cwd", str(data.get("cwd") or "")]
        argv += ["--source", str(data.get("source") or "")] if data.get("hook_event_name") == "SessionStart" else []
        argv += [] if ask is None else ["--ask", "on" if ask else "off"]
        argv += ["--busy", busy] if busy else []
        how = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **how)
    except Exception as problem:  # номер — удобство: чат работает при любой ошибке
        log(f"hook: {type(problem).__name__}: {problem}")


def event(session, claude_id="", at=0, source=None, cwd="", ask=None, busy=None):
    """Записать событие и поправить имя. Опоздавшее старое событие ничего не меняет."""
    at = at or time.time_ns()
    with locked():
        state = load()
        if not state["on"] or session in state["old"]:
            return
        chat = state["chats"].get(session)
        if chat is None:
            if source == "startup":
                name_new(state, session, claude_id, cwd)
            return
        if claude_id and claude_id not in chat["ids"]:
            # Другой разговор: продолжение этой вкладки или вложенный «claude -p», который унаследовал её номер.
            if chat["ids"] and source in (None, "startup"):
                return
            chat["ids"] = [*chat["ids"], claude_id][-50:]
        if source == "resume" and chat.get("busy") and at - chat.get("busy_at", 0) > RESUMED * 1e9:
            busy = "off"  # Orca закрыли посреди ответа: конец ответа уже не придёт
        before = take_main(state, session, at) if ask is False else []  # False — ответ или сообщение самого человека
        if ask is not None and at >= chat.get("ask_at", 0):
            chat.update(ask=ask, ask_at=at)
        if busy and at >= chat.get("busy_at", 0):
            on = busy != "off"
            chat["used"] = chat.get("used") or on
            since = chat.get("busy_since") if chat.get("busy") and on else at / 1e9
            chat.update(busy=busy if on else "", busy_at=at, busy_since=since, busy_until=at / 1e9 + BUSY_FOR.get(busy, 0))
        late = [s for s, c in state["chats"].items() if c.get("busy") and time.time() > c.get("busy_until", 0)]
        for other in late:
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
                sync(state, [session])


# ── Настройки Claude Code ────────────────────────────────────────────────

def settings_path():
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(os.path.realpath((Path(base) if base else Path.home() / ".claude") / "settings.json"))  # ссылку не заменяем файлом


# Папку модуля убрали без off: Python с пропавшим файлом выходит с кодом 2, а это для Claude Code запрет сообщения.
IF_THERE = "import os,runpy,sys; sys.argv.pop(0); os.path.isfile(sys.argv[0]) and runpy.run_path(sys.argv[0], run_name='__main__')"


def command():
    """Программа и список args: Claude Code запускает её без оболочки, пробелы и кавычки в путях не мешают."""
    return {"type": "command", "command": Path(sys.executable).as_posix(),
            "args": ["-I", "-c", IF_THERE, Path(__file__).resolve().as_posix(), "hook"], "timeout": 10}


def shell_line(argv):
    """Строка для оболочки. В Windows путь со скобкой, & или апострофом без кавычек её ломает."""
    return " ".join(f'"{a}"' if re.search(r"[^\w./:\-]", a) else a for a in argv) if WINDOWS else shlex.join(argv)


def ours(entry):
    return isinstance(entry, dict) and "orca_look.py" in f"{entry.get('command')} {entry.get('args')}"


def read_settings(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (ValueError, OSError) as problem:
        raise Problem(f"не могу прочитать настройки, ничего не меняю: {path} ({problem})") from None
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or not all(isinstance(v, list) for v in hooks.values()):
        raise Problem(f"непривычное устройство настроек, ничего не меняю: {path}")
    return data


def without_hooks(data):
    """Убрать только наши записи. Чужие и порядок остаются."""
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
    if not hooks and data.get("hooks") != {}:  # раздела не было или в нём были только наши записи
        del out["hooks"]
    return out


def with_hooks(data):
    data = without_hooks(data)
    hooks = dict(data.get("hooks", {}))
    for name, matcher in EVENTS.items():
        group = {"hooks": [command()]}
        hooks[name] = [*hooks.get(name, []), {"matcher": matcher, **group} if matcher else group]
    return {**data, "hooks": hooks}


def change_settings(path, change):
    old = read_settings(path)
    new = change(old)
    if new == old:
        return False
    if path.exists():
        copy = HOME / "backup" / f"settings-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}.json"
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, copy)
        print(f"Копия настроек: {copy}")
    write(path, json.dumps(new, ensure_ascii=False, indent=2) + "\n")
    return True


# ── Команды ──────────────────────────────────────────────────────────────

def marks(changes, reset=False):
    """Показать знаки или сменить. Открытые вкладки сразу получают новые, имена от человека остаются."""
    failed = []
    with locked():
        state = load()
        if reset or changes:
            own = {**({} if reset else state["marks"]), **changes}  # только своё: остальное и дальше идёт со страницы
            check_marks({**chosen_marks(), **own})
            state["marks"] = own
            save(state)
            if state["on"]:
                agents = tabs()
                failed = sync(state, [s for s in state["chats"] if s in agents], agents)
        now = marks_of(state)
    for key in [k for k, v in state["marks"].items() if now[k] != v]:
        print(f"Знак {state['marks'][key]} «{MARK_NAMES[key]}» не действует: на странице настройки он выбран для другого состояния")
    for key, name in MARK_NAMES.items():
        print(f"{now[key] or '—'}  {name} (--{key})")
    if failed:
        raise Problem("знаки сохранены, но не все имена поменялись: " + "; ".join(dict.fromkeys(failed)))


def safe_folder(value, what="Папка"):
    folder = Path(os.path.abspath(os.path.expanduser(value)))
    if folder.exists() and not folder.is_dir():
        raise Problem(f"{what}: это файл, а не папка: {folder}")
    if folder.parent == folder or same(folder, Path.home()):
        raise Problem(f"{what}: весь диск или домашняя папка не подходят, нужна отдельная папка")
    return folder


def look():
    state = load()
    path = settings_path()
    hooked = without_hooks(read_settings(path)) != read_settings(path)
    print(f"Оформление: {'включено' if state['on'] else 'выключено'}")
    print(f"Хуки в {path}: {'есть' if hooked else 'нет'}")
    if state["start"]:
        print(f"Стартовый проект: {state['start']}")
    agents = tabs()
    for item in orca("worktree", "list", "--limit", 10000).get("worktrees") or []:
        print(f"\n{item.get('displayName') or '(без имени)'} — {item.get('path')}")
        for session, agent in agents.items():
            if slashes(agent.get("worktreeId")) == slashes(item.get("id")):
                chat = state["chats"].get(session)
                mine = "" if chat and not chat.get("hands_off") else "  [имя не меняем]"
                print(f"  {agent.get('title') or '(без имени)'} · {agent.get('agent')}{mine}")
        for session, chat in state["chats"].items():
            if chat["space"] == slashes(item.get("id")) and session not in agents and not (chat.get("used") or chat.get("hands_off")):
                print(f"  {chat.get('title')} · пока без сообщений")


def on(start):
    folder = safe_folder(start, "Стартовая папка")
    path = settings_path()
    read_settings(path)  # испорченные настройки — остановка до любых изменений
    with locked():
        state = load()
        agents = tabs()
        new = not folder.exists() or not any(folder.iterdir())
        folder.mkdir(parents=True, exist_ok=True)
        if new:
            write(folder / "README.md", START_TEXT)
        if not workspace(folder):
            orca("repo", "add", "--path", folder, "--kind", "folder")
        if not state["on"]:
            state["old"] = sorted(set(state["old"]) | {s for s in agents if s not in state["chats"]})
        state.update(on=True, start=str(folder), settings=sorted({*state["settings"], str(path)}))
        save(state)  # до настроек: off должен знать, какой файл менялся
        change_settings(path, with_hooks)
    print(f"Включено. Стартовый проект: {folder}")
    print("Номера получат новые чаты Claude в Orca. Уже открытые вкладки не изменятся.")


def off():
    failed = []
    with locked():
        state = load()
        for name in sorted({*state["settings"], str(settings_path())}):
            try:
                if Path(name).exists() and change_settings(Path(name), without_hooks):
                    print(f"Хуки убраны: {name}")
                state["settings"] = [s for s in state["settings"] if s != name]
            except (Problem, OSError) as problem:
                failed.append(str(problem))
        state["on"] = False
        save(state)
        try:
            agents = tabs()
            for session, chat in list(state["chats"].items()):
                if chat.get("hands_off") or session in agents and (agents[session].get("title") or "").strip() not in (chat.get("title"), chat.get("pending")):
                    chat["hands_off"] = True
                if chat.get("hands_off") or session not in agents and chat.get("used"):  # вкладка давно закрыта
                    chat["hands_off"] = True
                    continue
                try:
                    orca("chat", "rename", "--session", session, "--name", chat["text"])
                    chat["hands_off"] = True
                except Problem as problem:
                    if session in agents:  # закрытой вкладки может уже не быть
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
    print("Выключено. Папки, ветки и чаты остались на месте.")
    if state["start"]:
        print(f"Стартовый проект «{Path(state['start']).name}» убирает из Orca сам человек: у программы Orca нет такой команды.")
    if failed:
        raise Problem("вернулось не всё, повтори off при открытой Orca: " + "; ".join(dict.fromkeys(failed)))


def project(value, name=None):
    folder = safe_folder(value, "Проект")
    if not folder.is_dir():
        raise Problem(f"Проект: папки нет: {folder}")
    top = git(folder, "rev-parse", "--show-toplevel", ok=True)
    if not top and (folder / ".git").exists():
        raise Problem("Проект: Git здесь уже есть, но не отвечает. Проверь его вручную: " + str(folder))
    if top and not same(top, folder):
        raise Problem(f"Проект: папка лежит внутри другого проекта: {top}")
    only_git(workspace(folder))
    with locked():
        state = load()
        if not top:
            git(folder, "init", "-b", "main")
            print("Создан Git проекта.")
        if git(folder, "rev-parse", "--verify", "-q", "HEAD", ok=True) is None:
            if not (folder / ".gitignore").exists():
                write(folder / ".gitignore", IGNORE)
            git(folder, "add", "--", ".gitignore")
            who = [] if git(folder, "config", "user.email", ok=True) else ["-c", "user.name=Orca", "-c", "user.email=orca@localhost"]
            git(folder, *who, "commit", "-m", "Start of the project", "--", ".gitignore")
            print("В Git сохранён только файл .gitignore. Остальные файлы сохрани сам, когда проверишь список: задача видит только то, что в Git.")
        here = workspace(folder)
        if not here:
            orca("repo", "add", "--path", folder)
            here = workspace(folder)
        if not here:
            raise Problem("Orca не показала новый проект. Открой его в Orca вручную")
        want = name or folder.name
        if here.get("displayName") != want and here.get("displayNameMode") in (None, "automatic"):
            state["renamed"][str(folder)] = want
            save(state)
            orca("worktree", "set", "--worktree", "id:" + here["id"], "--display-name", want)
        elif here.get("displayName") != want:
            print(f"Имя «{here['displayName']}» дал человек, оно осталось.")
    print(f"Проект в Orca: {folder}")


def session_of(result):
    launch = result.get("launch") if isinstance(result.get("launch"), dict) else result
    session = (launch.get("outcome") or {}).get("sessionId")
    if not session:
        raise Problem("агент запущен, но Orca не открыла его чатом: вкладка без номера")
    return session


def task(value, number, agent, prompt=None):
    if not re.fullmatch(r"\d{1,6}(?:\.\d{1,3})?[a-zа-я]?", number, re.I):
        raise Problem("Номер задачи — число, например 702 или 702.1")
    folder = safe_folder(value, "Проект")
    here = workspace(folder)
    if not here or git(folder, "rev-parse", "--verify", "-q", "HEAD", ok=True) is None:
        raise Problem("Это ещё не проект Orca с Git. Сначала команда project")
    only_git(here)
    changed = git(folder, "status", "--porcelain", ok=True)
    if changed:
        print(f"ВНИМАНИЕ: в проекте не сохранено в Git файлов: {len(changed.splitlines())}. Задача их не увидит.")
    label = AGENTS.get(agent, agent)
    slug = re.sub(r"[^a-z0-9]+", "-", f"job-{number}-{agent}".lower()).strip("-") + time.strftime("-%Y-%m-%d-%H%M%S")
    with locked():
        state = load()
        made = orca("worktree", "create", "--repo", "id:" + here["id"].split("::")[0], "--name", slug, "--branch", slug, "--agent", agent,
                    "--surface", "chat", *(["--prompt", prompt] if prompt else []), timeout=120)
        tree = made.get("worktree") or {}
        print(f"Копия проекта: {tree.get('path')}\nВетка: {slug}")
        failed = []
        try:
            session = session_of(made)  # агент уже работает: сначала запись, потом имена
            add_chat(state, session, tree.get("id"), f"Задача {number}", {}, True)
            save(state)
            failed = sync(state, [session])
        except Problem as problem:
            failed.append(str(problem))
        try:
            if tree.get("id"):
                orca("worktree", "set", "--worktree", "id:" + tree["id"], "--display-name", f"Задача {number} · {label}")
        except Problem as problem:
            failed.append(str(problem))
    if failed:
        raise Problem("задача уже запущена, второй раз не запускай. Не всё получилось: " + "; ".join(failed))
    print(f"Задача {number} · {label} запущена.")


def following(handoff, agent=None):
    mine = os.environ.get("ORCA_AGENT_SESSION_ID")
    if not mine:
        raise Problem("Команда next работает только из чата Orca")
    note = Path(os.path.abspath(handoff))
    if not note.is_file() or not note.read_text(encoding="utf-8", errors="replace").strip():
        raise Problem(f"Нет файла передачи или он пустой: {note}")
    with locked():
        state = load()
        agents = tabs()
        me = agents.get(mine)
        if not me or me.get("kind") != "chat":
            raise Problem("Этой вкладки нет в списке чатов Orca")
        old, space = state["chats"].get(mine), me["worktreeId"]
        if old and old.get("closed"):
            raise Problem("Эта вкладка уже передала работу")
        text = old["text"] if old else me.get("workspace")
        if text in ("", None, "main", "master"):
            text = me.get("repo") or text or "чат"
        made = orca("agent", "launch", "--agent", agent or me.get("agent") or "claude", "--worktree", "id:" + space, "--surface", "chat",
                    "--focus", "--prompt", f"Ты продолжаешь работу другого чата. Прочитай файл передачи и продолжай с места остановки: {note}", timeout=120)
        session = session_of(made)
        for chat in state["chats"].values():
            if chat["space"] == slashes(space):
                chat["main"] = False
        add_chat(state, session, space, text, agents, True)
        if old:
            old["closed"] = True
        save(state)
        failed = sync(state, [session, *(s for s, c in state["chats"].items() if c["space"] == slashes(space) and s != session and s in agents)], agents)
    print(f"Работа передана во вкладку «{state['chats'][session].get('title') or 'без номера'}».")
    if not old or old.get("hands_off"):
        print("Имя прежней вкладки не менялось: его дала не эта программа.")
    if failed:
        raise Problem("передача состоялась, но не все имена поменялись: " + "; ".join(failed))


def guard(value):
    folder = safe_folder(value, "Проект")
    top = git(folder, "rev-parse", "--show-toplevel", ok=True) if folder.is_dir() else None
    if not top or not same(top, folder):
        raise Problem("Нужна основная папка проекта с Git")
    path = folder / "orca.yaml"
    argv = [Path(sys.executable).as_posix(), "-I", (Path(__file__).resolve().parent / "archive_guard.py").as_posix()]
    line = shell_line(argv)
    text = "\n".join(("scripts:", "  archive: |", "    " + line, ""))
    if path.exists():
        if "archive_guard.py" in path.read_text(encoding="utf-8", errors="replace"):
            print("Сторож уже записан.")
            return
        raise Problem(f"Файл уже есть, не меняю: {path}. Добавь в него вручную:\n{text}")
    write(path, text)
    print(f"Создан {path}. В Git он не сохранён: в нём путь этого компьютера.")
    print("Перед первым запуском Orca спросит, доверяешь ли ты этому файлу. Без согласия сторож не работает.")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("look")
    sub.add_parser("on").add_argument("--start", required=True)
    sub.add_parser("off")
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
        p.add_argument("--" + key, metavar="ЗНАК", help=name + (". none — без знака" if key == "ready" else ""))
    sub.add_parser("hook")
    p = sub.add_parser("event")
    p.add_argument("--session", required=True)
    p.add_argument("--claude-id", default="")
    p.add_argument("--at", type=int, default=0)
    p.add_argument("--source")
    p.add_argument("--cwd", default="")
    p.add_argument("--ask", choices=("on", "off"))
    p.add_argument("--busy", choices=(*BUSY_FOR, "off"))
    a = parser.parse_args(argv)
    if a.mode == "hook":
        hook()
        return 0
    try:
        if a.mode == "look":
            look()
        elif a.mode == "on":
            on(a.start)
        elif a.mode == "off":
            off()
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
            event(a.session, a.claude_id, a.at, a.source, a.cwd, a.ask and a.ask == "on", a.busy)
        return 0
    except (Problem, OSError) as problem:
        print(f"Ошибка: {problem}", file=sys.stderr)
        log(f"{a.mode}: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
