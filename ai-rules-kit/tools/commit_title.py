"""Единые заголовки записей Git: «SITE/P1/140 · что сделано · Opus 5.6» — проект / этап / задача, итог, модель.

  python -I commit_title.py install --repo "<папка>" [--code SITE] [--published] --consent   включить в одном проекте, только после «да»
  python -I commit_title.py uninstall --repo "<папка>"          выключить, прежние записи останутся как есть
  python -I commit_title.py pipelines --repo "<папка>"          создать или дополнить список этапов PIPELINES.md
  python -I commit_title.py find SITE/P1/140 --repo "<папка>"   найти записи: можно P1, 140, SITE/140

Пиши коротко: git commit -m "140: что сделано". Остальное допишет проверка commit-msg этого проекта.
  номера нет    — берётся из имени ветки (t140-…, job-140-…) или из «(ticket 140)», иначе 0
  ✔ после номера — задача закрыта: «140 ✔: …» или в этой же записи её файл получил Status: done
  P             — номер этапа из PIPELINES.md, P0 — этап неизвестен
  модель        — из строки Co-Authored-By или с конца заголовка: «140: что сделано · gpt-5.2»
Слияния, отмены и выпуски («v1.2.3») не меняются. Запись не останавливается никогда: при любой ошибке сообщение остаётся как было.
--published — для проекта с адресом в интернете: заголовки увидят все, кто видит проект. Нужно отдельное «да».
Коды: 0 — сделано, 1 — нельзя или ничего не найдено, 3 — на компьютере нет Git.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))  # под python -I папка скрипта не в пути
from git_point import NoGit, Refused, find_git

LIST, MARK = "PIPELINES.md", "commit_title.py"
WAIT = 15  # секунд на всю работу внутри записи
CODE = r"(?!P\d)[A-Z][A-Z0-9]{1,5}"  # «P1» — этап, а не код
TICKET = r"\d+[a-zа-я]?"
MANY = rf"{TICKET}(?:\s*[,+]\s*{TICKET})*"
READY = re.compile(rf"(?P<code>{CODE})/P(?P<pipe>\d+)/(?P<ticket>[\w+]+)(?P<done> ✔)? · (?P<text>.+)")
SHORT = re.compile(rf"(?:(?P<code>{CODE})[/-])?(?:[PР](?P<pipe>\d+)/)?(?:(?:ticket|тикет|задача)\s+)?#?(?P<ticket>{MANY})\s*(?P<done>✔|done|готово)?\s*:\s+(?P<text>.+)", re.I)
MENTION = re.compile(rf"\((?:ticket|тикет|задача)\s+({TICKET})\)", re.I)
BRANCH = re.compile(rf"(?:^|/)(?:t|job-)({TICKET})(?=-|$)", re.I)
KEEP = re.compile(r"(?:merge|revert|reapply|слияние)\b|(?:fixup|squash|amend)!|(?:(?:release|version|выпуск|версия)\s+)?v?\d+\.\d+|(?:release|version|выпуск|версия)\s+v?\d", re.I)
SCISSORS = re.compile(r"(?m)^\S+ -{24} >8 -{24}\r?$")  # ниже этой строки Git показывает правки (commit -v), это не сообщение
END = r"(?:closed|done|resolved|wontfix|cancell?ed|закрыт|готово|отмен)"  # любое другое состояние — задача открыта
CLOSED, WAS_OPEN = re.compile(rf"^\+Status: *{END}", re.I | re.M), re.compile(rf"^-Status: *(?!{END})\S", re.I | re.M)
OPEN = re.compile(rf"^Status: *(?!{END})\S", re.I | re.M)
ROW, CELL = re.compile(r"\s*\|\s*P\d+\s*\|"), re.compile(r"(?<!\\)\|")  # «\|» внутри ячейки — не граница
SIGNED = re.compile(r"[A-Za-z][A-Za-z-]*-by: ", re.I)
LAST = re.compile(r"Последний номер: P(\d+)")
MODEL = re.compile(r"\b(?:claude[ -](?P<c>opus|sonnet|haiku|fable)[ -](?P<cv>\d+(?:[.-]\d{1,2}(?!\d))?)"
                   r"|gpt[ -](?P<g>\d+(?:\.\d+)?)(?:[ -](?P<gt>[a-z]+))?"
                   r"|gemini[ -](?P<m>\d+(?:\.\d+)?)(?:[ -](?P<mt>[a-z]+))?)", re.I)
LATIN = {**dict(zip("абвгдеёжзийклмнопрстуфхцчшщыэюяіїєґәғқңөұүһ",
                    "a b v g d e e zh z i y k l m n o p r s t u f h c ch sh sch y e yu ya i i e g a g k n o u u h".split())), "ъ": "", "ь": "", "ß": "ss"}
HEAD = "| № | Папка задач | Цель | Начало | Конец | Итог |\n|---|---|---|---|---|---|\n"


def model_name(text, whole=False):
    """«Claude Opus 5.6 <…>», claude-opus-5-6 → Opus 5.6; gpt-5.2-codex → GPT 5.2 Codex. Незнакомая → «»."""
    m = (MODEL.fullmatch if whole else MODEL.search)((text or "").replace("_", "-"))
    if not m:
        return ""
    if m["c"]:
        return f"{m['c'].title()} {m['cv'].replace('-', '.')}"
    name, number, kind = ("GPT", m["g"], m["gt"]) if m["g"] else ("Gemini", m["m"], m["mt"])
    return f"{name} {number}" + (f" {kind.title()}" if kind else "")


def code_from(name):
    """Код из имени папки: первые буквы слов, у одного слова — его начало. Нет хотя бы двух букв — «»."""
    plain = "".join(LATIN.get(c, c) for c in unicodedata.normalize("NFC", name).lower())
    plain = "".join(c for c in unicodedata.normalize("NFKD", plain) if not unicodedata.combining(c))
    words = re.findall(r"[a-z]+", plain)
    code = "".join(word[0] for word in words) if len(words) > 1 else "".join(words)
    return code[:4].upper() if len(code) > 1 else ""


def cells(line):
    return CELL.split(line.strip().strip("|"))


def own_table(lines):
    """Номера строк нашей таблицы: (заголовок, [этапы]). Чужие таблицы в том же файле не трогаем. Нет нашей — (None, [])."""
    head = next((n for n, line in enumerate(lines) if [c.strip() for c in cells(line)[:2]] == ["№", "Папка задач"]), None)
    rows, gap = [], False
    for n in range(head + 1 if head is not None else len(lines), len(lines)):
        if not lines[n].strip():
            gap = True  # пустая строка внутри таблицы: этапы могут идти дальше
        elif ROW.match(lines[n]):
            rows.append(n)
        elif gap or not lines[n].lstrip().startswith("|"):
            break
    return head, rows


class Project:
    def __init__(self, folder=".", inside=False):
        self.program, self.cwd = find_git(), Path(folder).resolve()
        # Внутри записи Git сам говорит, какой список файлов записывает. Снаружи чужие GIT_… только мешают.
        self.env = {k: v for k, v in os.environ.items() if inside or not k.startswith("GIT_")}
        if not self.cwd.is_dir():
            raise Refused(f"Нет такой папки: {folder}")
        common = self.git("rev-parse", "--git-common-dir")
        if not common:
            raise Refused(f"В папке {self.cwd} Git не включён или не открывается")
        self.common = (self.cwd / common).resolve()
        top = self.git("rev-parse", "--show-toplevel")
        if not top:
            raise Refused(f"{self.cwd} — служебная папка Git, а не проект")
        self.top = Path(top).resolve()
        if not inside and not os.path.samefile(self.top, self.cwd):
            raise Refused(f"Git включён не здесь, а в папке выше: {self.top}. Спроси человека; согласен — повтори с --repo \"{self.top}\"")
        # У отдельной рабочей копии задачи и список этапов — в главной папке.
        self.main = self.common.parent if self.common.name == ".git" else self.top

    def git(self, *args, cwd=None):
        done = subprocess.run([self.program, "-c", "core.quotepath=false", "-c", "core.fsmonitor=false", *args], cwd=cwd or self.cwd, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=60, stdin=subprocess.DEVNULL, env=self.env)
        return done.stdout.strip() if done.returncode == 0 else ""

    def code(self):
        return self.git("config", "--local", "kit-title.code") or code_from(self.main.name)

    def issues(self):
        """Папки с задачами: issues проекта и .scratch/<этап>/issues."""
        return [f for f in [self.main / "issues", *sorted(self.main.glob(".scratch/*/issues"))] if f.is_dir()]

    def key(self, issues):
        return issues.relative_to(self.main).as_posix()

    def pipelines(self):
        """{папка задач: (номер, закончен ли)}"""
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
        """-> (номер этапа, файл задачи или None, напоминание)"""
        known, files = self.pipelines(), self.files(ticket) if ticket != "0" else []
        number = lambda f: known.get(self.key(f.parent), (0, False))  # noqa: E731
        if wanted is not None:
            files = [f for f in files if number(f)[0] == wanted]
            return wanted, files[0] if len(files) == 1 else None, ""
        if len(files) > 1:  # один номер в разных этапах: берём идущий, если он один
            files = [f for f in files if self.key(f.parent) in known and not number(f)[1]]
            if len(files) != 1:
                return 0, None, f"задача {ticket} есть в нескольких этапах, поставлен P0. Пиши с номером: \"P2/{ticket}: …\""
        if files:
            missing = self.key(files[0].parent) not in known
            return number(files[0])[0], files[0], f"папки {self.key(files[0].parent)} нет в {LIST}: выполни команду pipelines" if missing else ""
        running = [n for n, closed in known.values() if not closed]
        return running[0] if len(running) == 1 else 0, None, ""  # идут несколько — не угадываем


def build(message, project, comment=""):
    """-> (новое сообщение, напоминание). comment — знак комментария, если открывали редактор."""
    lines = message.split("\n")
    at = next((n for n, line in enumerate(lines) if line.strip() and not (comment and line.startswith(comment))), None)
    subject = lines[at].strip() if at is not None else ""
    if not subject or KEEP.match(subject):
        return message, ""
    if all(SIGNED.match(line) for line in lines if line.strip() and not (comment and line.startswith(comment))):
        return message, ""  # одни подписи (commit -s): человек ничего не написал, Git сам отменит запись
    own, ready = project.code(), READY.fullmatch(subject)
    if not own or ready and ready["code"] != own:  # запись перенесли из другого проекта
        return message, ""
    found = ready or SHORT.fullmatch(subject)
    if found and found["code"] and found["code"].upper() != own:  # «utf-8: …» — не задача 8
        found = None
    if found:
        ticket = re.sub(r"\s*[,+]\s*", "+", found["ticket"]).lower()
    else:
        guess = MENTION.search(subject) or BRANCH.search(project.git("symbolic-ref", "--short", "-q", "HEAD"))
        ticket = guess[1].lower() if guess else "0"
    pipe, file, note = project.place(ticket, int(found["pipe"]) if found and found["pipe"] else None)
    done = bool(found and found["done"])
    if file and not done and "+" not in ticket:  # две задачи в одной записи: ✔ только рукой
        change = project.git("diff", "--cached", "--no-color", "--no-ext-diff", "-U0", "--", file.relative_to(project.main).as_posix(), cwd=project.top)
        done = bool(CLOSED.search(change) and WAS_OPEN.search(change))  # перенос закрытой задачи — не закрытие
    text = found["text"].strip() if found else subject
    body, _, end = text.rpartition(" · ")
    model = model_name(end, whole=True) or model_name("claude " + end, whole=True)
    if body and model:  # модель уже названа
        text = body
    else:
        model = next(filter(None, map(model_name, re.findall(r"(?im)^Co-Authored-By:\s*([^<\n]+)", message))), "")
    lines[at] = f"{own}/P{pipe}/{ticket}{' ✔' if done else ''} · {text}" + (f" · {model}" if model else "")
    if ticket == "0" and not note:
        note = "нет номера задачи, поставлен 0. В следующий раз: git commit -m \"<номер>: <что сделано>\""
    return "\n".join(lines), note


def untouched(message, comment, project):
    """Шаблон commit.template не тронут — Git сам отменит запись, не мешаем."""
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
        return  # Git подпишет запись другой кодировкой, и наши знаки испортятся
    if project.git("remote") and project.git("config", "--local", "--type=bool", "kit-title.published") != "true":
        print(f"{MARK}: у проекта появился адрес в интернете, заголовок не изменён. Спроси человека: install --published", file=sys.stderr)
        return
    before = path.read_bytes().decode("utf-8-sig")
    comment = ""
    if os.environ.get("GIT_EDITOR") != ":":  # «:» Git ставит, когда редактор не открывали: тогда «#» — обычный текст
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
    """Git завис или компьютер занят: запись идёт дальше со старым заголовком."""
    try:
        os.write(2, f"{MARK}: заголовок не изменён: не успел за {WAIT} с\n".encode("utf-8"))
    finally:
        os._exit(0)


def find(query, project):
    m = re.fullmatch(rf"(?:({CODE})(?:[/-]|$))?(?:P(\d+)(?:/|$))?({TICKET})?", query.strip(), re.I)
    if not m or not any(m.groups()):
        raise Refused("Что искать: SITE/P1/140, SITE/140, P1 или 140")
    code, pipe, ticket = (m[1] or "").upper(), m[2], (m[3] or "").lower()
    pattern = re.compile(rf"{code or CODE}/P{pipe or '[0-9]+'}/" + (rf"(?:\w+\+)*{ticket}(?!\w)" if ticket else ""))
    old = ticket and not pipe and re.compile(rf"(?:ticket |тикет |задача )?#?{ticket}(?: ✔)?[:,]|.*\((?:ticket|тикет|задача) {ticket}\)", re.I)  # записи до включения
    rows = (line.split("\x1f") for line in project.git("log", "--all", "--date=format:%d.%m.%Y %H:%M", "--format=%ad%x1f%h%x1f%s").splitlines())
    return [f"{day} | {commit} | {title}" for day, commit, title in rows if pattern.match(title) or old and old.match(title)]


def goal(folder):
    for name in ("plan.md", "spec.md"):
        if (folder / name).is_file() and (m := re.search(r"(?m)^# (.+)$", (folder / name).read_text(encoding="utf-8-sig", errors="replace"))):
            return m[1].replace("|", "/").strip()[:90]
    return folder.name


def sync(project):
    """Новые папки с задачами получают следующий номер; номера не повторяются. Готовые строки не меняются, кроме пустого конца и своего же итога."""
    path = project.main / LIST
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else f"# Этапы — {project.main.name}\n\nНомер P стоит в каждой записи Git: `проект/P-номер/задача`. Номера не повторяются. Последний номер: P0\n\n{HEAD}"
    known, facts = project.pipelines(), {}
    for folder in project.issues():
        issues = [f.read_text(encoding="utf-8-sig", errors="replace") for f in folder.glob("*.md")]
        if issues:
            stamps = [int(x) for x in project.git("log", "--format=%ct", "--", ".", cwd=folder).split()] or [int(f.stat().st_mtime) for f in folder.glob("*.md")]
            facts[project.key(folder)] = min(stamps), max(stamps), len(issues), sum(bool(OPEN.search(t)) for t in issues)
    day = lambda s: time.strftime("%d.%m.%Y", time.localtime(s))  # noqa: E731
    before, stored = text, LAST.search(text)
    rows, last = [], max([n for n, _ in known.values()] + [int(stored[1]) if stored else 0])  # строку убрали — номер занят
    for name, (first, end, total, left) in sorted(facts.items(), key=lambda x: (x[1][0], x[0])):
        if name not in known:
            last += 1
            rows.append(f"| P{last} | `{name}` | {goal((project.main / name).parent)} | {day(first)} | {'' if left else day(end)} | {f'открыто {left} из {total}' if left else f'закрыто: {total}'} |")
    lines = text.rstrip("\n").split("\n")
    head, own = own_table(lines)
    for n in own:
        cell = cells(lines[n])
        fact = facts.get(cell[1].strip().strip("`")) if len(cell) >= 6 else None
        if fact and not fact[3] and not cell[4].strip("—- "):
            cell[4] = f" {day(fact[1])} "
            if re.match(r"\s*(открыто|$)", cell[5]):
                cell[5] = f" закрыто: {fact[2]} "
            lines[n] = "|" + "|".join(cell) + "|"
        elif fact and fact[3] and re.match(r"\s*закрыто: \d+\s*$", cell[5]):  # конец ставила программа, задачи появились снова
            cell[4], cell[5] = "  ", f" открыто {fact[3]} из {fact[2]} "
            lines[n] = "|" + "|".join(cell) + "|"
    if rows and head is None:
        lines += ["", *HEAD.rstrip("\n").split("\n")]
        head = len(lines) - 2
    if rows:
        end = own[-1] if own else head + 1  # head + 1 — черта под заголовком
        lines[end + 1:end + 1] = rows  # сразу под таблицей, а не в конец файла
    text = "\n".join(lines) + "\n"
    text = LAST.sub(f"Последний номер: P{last}", text, count=1) if stored else text + (f"\nПоследний номер: P{last}\n" if last else "")
    if text != before and (rows or known):
        path.write_bytes(text.encode("utf-8"))
    return len(rows)


def hook_text():
    """Программы или Python больше нет — запись идёт как обычно."""
    python, tool = (shlex.quote(Path(p).as_posix()) for p in (sys.executable, Path(__file__).resolve()))
    return f"#!/bin/sh\n# {MARK}: единый заголовок записи. Запись не останавливает никогда.\n[ -f {tool} ] && {python} -I {tool} hook \"$1\"\nexit 0\n"


def hook_place(project):
    folder = (project.cwd / project.git("rev-parse", "--git-path", "hooks")).resolve()
    path = project.common / "hooks" / "commit-msg"  # наша проверка бывает только здесь, даже если Git потом направили в другую папку
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() and not path.is_symlink() else ""
    # Дописанное человеком делает проверку его собственной. Пути к Python и программе могли смениться.
    start = hook_text().partition("[ -f ")[0]
    ours = re.fullmatch(re.escape(start) + r"\[ -f [^\n]+ \] && [^\n]+ -I [^\n]+ hook \"\$1\"\nexit 0\n", text) is not None
    if not ours and f"# {MARK}:" in text:
        raise Refused(f"Проверку {path} кто-то дополнил. Её не меняю: покажи человеку, что в ней дописано")
    return folder, path, ours


def install(project, code, published, consent):
    folder, path, ours = hook_place(project)
    if folder != project.common / "hooks":
        raise Refused(f"У проекта своя папка проверок Git (core.hooksPath): {folder}. Она может быть общей для всех проектов, её не меняю")
    if os.path.lexists(path) and not ours:
        raise Refused(f"У проекта уже есть своя проверка commit-msg: {path}. Её не меняю")
    code = (code or project.code()).upper()
    if not re.fullmatch(CODE, code):
        raise Refused("Назови код проекта: --code, от 2 до 6 латинских букв и цифр, первая — буква")
    if project.git("remote") and not published:
        raise Refused("У проекта есть адрес в интернете: номера задач и модель в заголовках увидят все, кто видит проект. Скажи это человеку; отдельное «да» — повтори с --published")
    if not consent:
        raise Refused(f"Заголовки всех новых записей в {project.top}, и ваших тоже, будут такими: «{code}/P1/140 · что сделано · модель». Прежние не изменятся. После «да» повтори с --consent")
    for name, value in (("code", code), ("published", str(bool(published)).lower())):
        project.git("config", "--local", f"kit-title.{name}", value)
    if project.git("config", "--local", "kit-title.code") != code:
        raise Refused("Git не записал код проекта в свои настройки")
    folder.mkdir(parents=True, exist_ok=True)
    with open(path, "wb" if ours else "xb") as file:  # x: чужую проверку, появившуюся в эту секунду, не перезаписать
        file.write(hook_text().encode("utf-8"))
    path.chmod(0o755)
    return f"Включено: {project.top}. Код проекта — {code}. Пиши: git commit -m \"140: что сделано\""


def uninstall(project):
    _, path, ours = hook_place(project)
    if not ours:
        return "Единые заголовки здесь не включены"
    os.replace(path, path.with_name("commit-msg.kit-off"))  # Git такой файл не запускает
    return f"Выключено: {project.top}. Прежние заголовки остались"


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["hook"]:
        try:  # заголовок — удобство, запись важнее
            hook(args[1])
        except Exception as exc:
            print(f"{MARK}: заголовок не изменён: {type(exc).__name__}: {exc}", file=sys.stderr)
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
            print("\n".join(rows) or "Ничего не нашлось")
            return int(not rows)
        print(install(project, args.code, args.published, args.consent) if args.command == "install" else
              uninstall(project) if args.command == "uninstall" else f"Новых этапов: {sync(project)}. Список: {project.main / LIST}")
    except NoGit as exc:
        print(exc, file=sys.stderr)
        return 3
    except (Refused, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Не сделано: {exc}", file=sys.stderr)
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
