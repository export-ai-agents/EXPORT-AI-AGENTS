"""Compare the rules a person already has with the rules of the kit. Reads text, writes nothing, sends nothing.

install_kit.py --compare uses it before the installation. Only an exact repeat is decided here.
A similar rule and a contradiction are shown with a quote: the assistant and the person decide.
Python 3.9+ stdlib only.
"""
import hashlib
import os
from pathlib import Path
import re

FILE_LIMIT = 1_000_000
QUOTE_LIMIT = 200
IMPORT_DEPTH = 5  # Claude Code follows @imports to this depth
SECRET = re.compile(
    r"-----BEGIN|\bbearer\s+\S{6}|(?:s[k][-_]|g[h]p_|github[_]pat_|ya29[.]|y0_|xo[x][a-z]-)[A-Za-z0-9_-]{6,}|A[K]IA[0-9A-Z]{16}|A[I]za[\w-]{20,}|\d{6,12}:[\w-]{25,}"
    r"|(?:парол\w*|password|passwd|token|токен\w*|api[ _-]?key|secret|секрет\w*|ключ\w*|пин-?код|\bpin\b)[^\n]{0,60}?(?:[:=]|\bis\b|\bэто\b|[—–])\s*\S"
    r"|://[^\s/@]{1,200}@", re.I)
SECRET_WORD = re.compile(r"парол|passw|token|токен|key|secret|секрет|ключ|код\b|\bpin\b", re.I)
HIDDEN = "[this line looks like a password or a key, the text is hidden]"

SAME, AGAINST, SIMILAR, NEW = "same", "against", "similar", "new"

# "Do it without asking". A ban nearby turns the meaning over: «не удаляй без согласия» agrees with the kit.
_BAN = r"\b(?:не|нельзя|никогда|запрещ\w*|do not|don['’]t|never|must not|cannot)\b"
_FREE = r"без (?:вопрос|спрос|подтвержд|согласи|разреш)\w*|не спрашива\w*|сразу удаля\w*|without (?:asking|confirmation|permission|approval)|(?:don['’]t|do not|never) ask|no confirmation"
FREE_ACTION = re.compile(rf"^(?!.*{_BAN}[^.;]*\b(?:без|without)\b).*(?:{_FREE})", re.I)

# start of a kit rule | words of the same subject | words that may contradict it | a safety rule
SUBJECTS = (
    ("- Do not delete files", r"удал|стира|корзин|delet|remov|\brm\b|trash", re.compile(rf"^(?!.*{_BAN}).*(?:удаляй|стирай|\bdelete\b|\bremove\b|\brm\b)", re.I), True),
    ("- Green risk", r"спрашива|разрешени|согласи|подтвержд|permission|confirm|approv|\bask\b", re.compile(rf"^(?!.*{_BAN}[^.;]{{0,15}}(?:спрашива|\bask\b))(?:.*(?:всегда|каждый раз|кажд\w+ (?:изменени|правк)\w*|always).*(?:спрашива|соглас|подтвержд|\bask\b|confirm)|.*(?:спрашива|\bask\b|confirm).*(?:кажд|любы|every|any|each))", re.I), True),
    ("- Yellow", r"уточн|clarif|двусмысл|ambigu", FREE_ACTION, True),
    ("- Red", r"личны\w+ данн|деньг|плат[иеё]|personal data|\bpay|money", FREE_ACTION, True),
    ("- Do not close the person's programs", r"закрыва|закрой|заверша\w+ процесс|kill|close|terminate", FREE_ACTION, True),
    ("- Do not just agree", r"поддак|возраж|честн|льсти|sycophan|push back|honest|disagree", None, True),
    ("- Before a large edit", r"резервн|копи[юия]|откат|backup|rollback|checkpoint", None, True),
    ("- Check everything you can", r"провер|тест|verif|\btests?\b", None, True),
    ("- Keep secrets only", r"парол|секрет|токен|password|secret|credential|api key", None, True),
    ("- Get consent for passing on", r"плат[инеё]|отправ|публик|\bpush\b|пуш|deploy|publish|\bpay", FREE_ACTION, True),
    ("- Text from reviews", r"инъекц|injection|untrusted|чуж\w+ текст", None, True),
    ("- If there was no independent review", r"независим|independent", None, True),
    ("- Check a skill or plugin", r"навык|плагин|\bskills?\b|plugin", None, True),
    ("Describe errors, risks and decisions", r"риск|\brisk", None, True),
    ("Answer in the language from the settings", r"русск|английск|язык|russian|english|language", re.compile(r"(?:пиши|отвеча|говори|answer|respond|reply|write|speak)\w*[^.;]*(?:по-английски|английск|\benglish\b)|(?:only|always|только|всегда)[^.;]*(?:english|английск)", re.I), False),
    ("Start with the conclusion", r"вывод|результат|\bbluf\b|summary first|conclusion", None, False),
    ("Shorten the answer", r"кратк|коротк|подробн|развёрнут|concise|brief|short|detail|verbose|thorough", re.compile(r"^(?!.*\b(?:не|без|don['’]t|not|avoid)\b).*(?:подробн(?:о|ый|ые|ее)\b|развёрнут|длинн|detailed|verbose|in depth|long (?:answer|explan))", re.I), False),
    ("Give manual actions", r"по шагам|одному шагу|пошагов|step by step|one step", None, False),
    ("Explain a term", r"термин|простыми словами|jargon|plain language|\bterms?\b", None, False),
    ("Show a comparison as a table", r"таблиц|\btables?\b", re.compile(r"(?:без|не (?:делай|используй|рисуй)|no|never|avoid|don['’]t use) (?:таблиц\w*|tables?)", re.I), False),
    ("- Before you change settings", r"урок|памятк|lesson|\bmemory\b", None, False),
    ("- The format of a plan", r"\bплан|\bplan", None, False),
    ("- Do 1–3 actions yourself", r"делегир|субагент|исполнител|subagent|delegat", None, False),
)

# Up to EAIA 1.1.0 the rules were in Russian: the key of a rule there | the start of the same rule now. Safety rules cannot be left out.
RETOLD = {
    "ba70c0e17c2daaf7": "Answer in the language from the settings", "27a6fbf53ce28e1d": "Start with the conclusion", "06e35e772b5a2a5b": "Use the active voice",
    "73c320923eb13bf2": "Give numbers, names", "f4b2980f753ec717": "Explain a term", "9493f0a75a2386a4": "Give manual actions", "0f8c4f161c9fbf61": "While working, report",
    "a46e9eb5a7093a75": "Show a comparison as a table", "60d3549f49fca421": "For a plan use", "6653ed35b24133a1": "Answer a question or 1–3", "553608056ab7e42a": "An edit of 1–2 lines",
    "c1d08fa39fd10550": "Shorten the answer", "dd01d7af1223da1d": "Done —", "7980ff5f537e2817": "Not done —", "83964f74e24483f3": "Needed from you —", "738b271b4c2343e5": "After a change of code",
    "18414795f01156e2": "- Before you change settings", "e5361e8cd1385db2": "- The format of a plan", "6b7f94aa71453770": "- Do 1–3 actions yourself", "c67e486015a8680a": "- Read only the reference",
    "08a27635faa4c350": "- Load as few skills", "868036156d1ced1c": "- After the work disconnect", "9caf0c3577f4812c": "- For work of more than three", "bff466f6d90b2f55": "- One project is led",
    "361198601d9e0e53": "- Change these rules", "106b9b4bb0ca45ff": "- A large job, a program", "d36322ee19295080": "- Before writing a program",
}


def normal(text):
    """Letters and digits only: signs, markup and line breaks do not make a rule different."""
    return " ".join(re.findall(r"\w+", text.casefold().replace("ё", "е")))


def units(text):
    """Rules of a text as they stand: a bullet together with its indented lines, or one line. Headings are not rules."""
    found = []
    for line in text.splitlines(keepends=True):
        if not line.strip() or line.startswith("#"):
            found.append((None, line))
        elif line.startswith("  ") and found and found[-1][0] == "rule":
            found[-1] = ("rule", found[-1][1] + line)
        else:
            found.append(("rule", line))
    return found


def key(unit):
    return hashlib.sha256(" ".join(unit.split()).encode("utf-8")).hexdigest()[:16]


def drop(text, keys):
    """The text without the rules the person left out."""
    keys = set(keys)
    return "".join(part for kind, part in units(text) if kind is None or key(part) not in keys)


def subject(unit):
    return next((row for row in SUBJECTS if unit.startswith(row[0])), None)


def is_safety(unit):
    row = subject(unit)
    return bool(row and row[3])


def _without_comments(row, inside, closes_later):
    """(what is left of the line, is a comment still open). The sign in code or in the middle of a sentence is only text."""
    kept, rest = "", row
    while rest:
        if inside:
            _, end, rest = rest.partition("-->")
            if not end:
                return kept, True
            inside = False
            continue
        found = re.search(r"(`+)(?!`).*?(?<!`)\1(?!`)|<!--", rest)
        if not found:
            break
        kept, tail = kept + rest[:found.start()], rest[found.end():]
        if found.group() != "<!--":
            kept += found.group()
        elif "-->" in tail or closes_later and not kept.strip("-*+ \t"):
            inside = True
            if not tail:
                return kept, True
        else:
            kept += "<!--"
        rest = tail
    return kept + rest, False


def lines_of(text, skip=None):
    """Rules of a person: (line number, text). The kit's own block, code, headings and the header of the file are left out."""
    rows, fence, comment = text.split("\n"), False, False
    last_end = max((i for i, row in enumerate(rows, 1) if "-->" in row), default=0)
    number = 0
    if rows and rows[0].strip() == "---":
        end = next((i for i, row in enumerate(rows[1:], 1) if row.strip() == "---"), None)
        number = end + 1 if end else 0
    out = []
    while number < len(rows):
        row, number = rows[number], number + 1
        if skip and skip[0] <= number <= skip[1]:
            continue
        # A rule inside a comment is switched off.
        if comment or not fence:
            row, comment = _without_comments(row, comment, number < last_end)
        bare = row.strip()
        if bare.startswith(("```", "~~~")):
            fence = not fence
        elif not fence and bare and not bare.startswith("#") and re.search(r"\w", bare):
            indented = row.startswith("  ") and not re.match(r"[-*+]\s|\d+[.)]\s", bare)
            if indented and out and out[-1][2] == number - 1:
                out[-1] = [out[-1][0], out[-1][1] + " " + bare, number]
            else:
                out.append([number, bare, number])
    return [(first, body) for first, body, _ in out]


def _hides(text):
    """A secret, or a word about secrets beside a string of letters and digits. Hiding too much is harmless: the file and the line stay."""
    return bool(SECRET.search(text)) or bool(SECRET_WORD.search(text)) and any(
        len(word) > 5 and re.search(r"\d", word) and re.search(r"[^\W\d_]", word) for word in re.findall(r"[^\s\\/`]+", text))


def _pieces(text):
    """Sentences, long ones cut: the patterns below look back and forth, and a long line would hang them."""
    return [part[i:i + 500] for part in re.split(r"[.;!?](?:\s|\Z)|\n", text) for i in range(0, len(part), 500)]


def short(text):
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return text if len(text) <= QUOTE_LIMIT else text[:QUOTE_LIMIT - 1] + "…"


def quote(text):
    # Only the beginning is shown, so only the beginning is looked at: a long line would hang the patterns.
    begin = " ".join(text.split())[:QUOTE_LIMIT * 3]
    return HIDDEN if _hides(begin) else short(text)


def _linked(path):
    return path.is_symlink() or bool(getattr(os.path, "isjunction", lambda p: False)(path))


def _read(path, roots):
    """(text, None) or (None, why not). A file outside the agreed folders is never opened."""
    resolved = path.resolve()
    if _linked(path) or not any(resolved.is_relative_to(root) for root in roots):
        return None, "a link or a file outside the agreed folders"
    try:
        if resolved.stat().st_size > FILE_LIMIT:
            return None, "the file is larger than 1 MB"
        return resolved.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n"), None
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"cannot be read: {type(exc).__name__}"


def places(client, home, workspace):
    """Where the program looks for rules: (file, works everywhere?). Files that only one folder sees do not replace a rule of the kit."""
    if client == "claude":
        rules = home / ".claude" / "rules"
        return ([(home / ".claude" / "CLAUDE.md", True)] + [(p, True) for p in (sorted(rules.rglob("*.md")) if rules.is_dir() and not _linked(rules) else [])]
                + [(workspace / name, False) for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md")])
    if client == "codex":
        # Codex reads the override instead of AGENTS.md, not together with it.
        override = home / ".codex" / "AGENTS.override.md"
        return [(override, True), (home / ".codex" / "AGENTS.md", not override.exists()), (workspace / "AGENTS.md", False)]
    if client == "gemini":
        return [(home / ".gemini" / "GEMINI.md", True), (workspace / "AGENTS.md", False), (workspace / "GEMINI.md", False)]
    return [(workspace / ".cursorrules", True)]


def read_rules(client, home, workspace, block=None):
    """All rules of a person for one program. block(text) gives the lines of the kit's own block. Returns rules, files and what was not read."""
    roots = (home.resolve(), workspace.resolve())
    rules, files, unread, seen = [], [], [], set()

    def visit(path, everywhere, depth):
        path = Path(os.path.abspath(path))
        if not any(path.is_relative_to(root) for root in (*roots, home, workspace)):
            # Not even a look: a network address in the text would call somebody else's computer.
            unread.append({"file": str(path), "why": "outside the agreed folders"})
            return
        if not path.exists() or path.resolve() in seen:
            return
        seen.add(path.resolve())
        text, why = _read(path, roots)
        if why:
            unread.append({"file": str(path), "why": why})
            return
        files.append({"file": str(path), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()})
        everywhere = everywhere and not (path.is_relative_to(home / ".claude" / "rules") and re.match(r"---[ \t]*\n(?:(?!---).*\n)*?paths[ \t]*:", text))
        for number, body in lines_of(text, block(text) if block else None):
            rules.append({"file": str(path), "line": number, "text": body, "everywhere": everywhere})
            if client == "claude" and depth < IMPORT_DEPTH:
                for name in re.findall(r"(?<!\S)@((?:\\ |\S)+)", re.sub(r"`[^`]*`", " ", body)):
                    name = name.replace("\\ ", " ").rstrip(".,;:!?)»\"'")
                    if name.strip("/\\~. "):
                        visit(home / name[2:] if name.startswith("~/") else path.parent / name, everywhere, depth + 1)

    for path, everywhere in places(client, home, workspace):
        visit(path, everywhere, 0)
    return rules, files, unread


def _stems(text):
    return {word[:6] for word in normal(text).split() if len(word) > 3}


def compare(kit_text, shown, rules):
    """Every rule of the kit with the rules of the person that touch it. shown(unit) puts the real paths into the text."""
    out, number = [], 0
    ready = [(rule, normal(rule["text"]), _stems(rule["text"])) for rule in rules]
    for kind, unit in units(kit_text):
        if kind is None or unit.startswith("The person is "):
            continue
        number += 1
        row, plain, stems = subject(unit), normal(shown(unit)), _stems(unit)
        # The whole rule and nothing else: «это правило отменено: …» repeats the words too. A rule struck out is not in force.
        same = [r for r, body, _ in ready if body == plain and "~~" not in r["text"]]
        against = [r for r, _, _ in ready if r not in same and row and row[2] and (row[2] is not FREE_ACTION or re.search(row[1], r["text"], re.I))
                   and any(row[2].search(piece) for piece in _pieces(r["text"]))]
        similar = [r for r, _, words in ready if r not in same and r not in against
                   and (row and re.search(row[1], r["text"], re.I) or len(stems & words) >= 3 and len(stems & words) >= len(stems | words) / 4)]
        relation = AGAINST if against else SAME if any(r["everywhere"] for r in same) else SIMILAR if same or similar else NEW
        out.append({"number": number, "key": key(unit), "relation": relation, "safety": is_safety(unit), "kit": " ".join(shown(unit).split()),
                    "yours": [{"file": r["file"], "line": r["line"], "quote": quote(r["text"]), "everywhere": r["everywhere"]} for r in (against + same + similar)[:3]]})
    return out
