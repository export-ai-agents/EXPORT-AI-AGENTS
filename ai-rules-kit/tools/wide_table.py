"""A comparison table -> HTML for the Orca chat. The same for every AI (Claude, Codex, Gemini).

The look is a comparison in a shop: the items stand side by side (a column each), the features
(What it is, Decision, AI score, Why, …) go in rows, their names are in the grey column on the left.
Above every item is a stripe in the colour of the decision. Many items: the table scrolls, the names stay.

The data: a markdown table (cheaper, ≈20% fewer tokens) or JSON (begins with "{").
  Markdown: features in rows, items in columns: "| Feature | 1. A | 2. B |", below "| What it is | … | … |" and so on.
  The words of rules/tables.md are recognised in English and in the language of the table (table_words.json).
  Before the table there may be "### Title" and "**Conclusion:** …", after it a caption. More in rules/tables.md.
Outside Orca (no ORCA_CHAT_SCRATCH_DIR) it prints a text for the answer; --open opens the browser,
--text prints the text in Orca too, --blocks makes the text a block for each item.
--flip turns the table: the items go in rows, the features in columns (the data stays the same; good for steps in order).
Start (one call is best, the data stands in the command, a quoted heredoc):
  Bash:        python -I wide_table.py - <<'EOF'
               { …JSON… } or a markdown table
               EOF
  PowerShell:  $OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); @'
               { …JSON… }
               '@ | python -I wide_table.py -
               (without it PowerShell 5.1 turns letters outside English into "?")
  Write paths in the data with "/" (in Bash "\\" becomes "\", and "\n" "\t" in a path spoil the text).
Another way: python -I wide_table.py <data.json>
It writes the HTML to ORCA_CHAT_SCRATCH_DIR (or the folder out next to it) and prints the line ::orca-visual.

The JSON (UTF-8, a BOM is fine):
{
  "title": "Title", "meta": "optional: topic · date",
  "answer": "the conclusion of the AI in one line; **bold** becomes green",
  "rows": [
    {"name": "Name", "desc": "what it is, in one line",
     "verdict": "do|later|no|done|part" or any text,
     "score": 1-5, "why": "why this score",
     "fields": [["Before", "...", "was"], ["After", "...", "now"],
                ["Savings", 4, "bars"], ["Difficulty", 1, "dots"],
                ["Source", "docs/costs", "src"], ["Where", "video.txt", "mono"],
                ["Name of a feature", "plain text"]],
     "note": "optional"}
  ],
  "foot": "optional: how it was scored"
}
The order of the rows: What it is, Decision, AI score, Why, then the names from fields (as they
first appear), then Note. An item has no such feature: "—" in the cell.
Kinds of a feature: was (red), now (green), bars (1-5 bars), dots (1-3 dots),
src (a framed link), mono (fixed width), no kind — plain text. Empty/None -> "—".
"""
import html
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the folder of the script out of the path
import table_words  # noqa: E402  words in the language of the person
from table_words import say  # noqa: E402
try:
    import table_theme  # the look the person chose (table_theme.json)
except ImportError:  # the program was copied without it: the plain look
    table_theme = None

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

VERDICTS = {  # code: (word, class of the mark, colour of the stripe)
    "do": ("Do it", "p-do", "#16a34a"), "later": ("Later (decision)", "p-later", "#f59e0b"),
    "no": ("Not needed", "p-no", "#94a3b8"), "done": ("Done (decision)", "p-do", "#16a34a"),
    "part": ("Partly", "p-later", "#f59e0b"),
}
ANY = ("p-any", "#3b82f6")
NO_STRIP = "var(--border,#ddd)"

CSS = """body{margin:0;font-family:var(--font-sans,system-ui);color:var(--foreground,#171717);font-size:13px;line-height:1.4}
.meta{font-size:11px;color:var(--muted-foreground,#888);margin:0 0 4px}h3{margin:0 0 8px;font-size:15px}
.ans{padding:10px 14px;margin:0 0 10px;border:1px solid var(--border,#ddd);border-radius:var(--radius,8px);background:var(--card,#fff);max-width:760px}.ans b{color:#16a34a}
.ai{display:inline-block;font-size:10px;font-weight:700;border-radius:4px;padding:0 4px;margin-right:6px;color:#a855f7;border:1px solid #a855f7;vertical-align:1px}
.scroll{overflow-x:auto;border:1px solid var(--border,#ddd);border-radius:var(--radius,8px);background:var(--card,#fff)}
table{border-collapse:separate;border-spacing:0;font-size:12px;width:100%}
th,td{padding:7px 12px;border-bottom:1px solid var(--border,#eee);border-right:1px solid var(--border,#eee);vertical-align:top;text-align:left}
tbody tr:last-child>*{border-bottom:0}th:last-child,td:last-child{border-right:0}
thead th{border-top:4px solid var(--border,#ddd);border-bottom:1px solid var(--foreground,#171717);min-width:150px;max-width:230px;background:var(--card,#fff)}
.lab{position:sticky;left:0;z-index:1;width:104px;min-width:104px;font-size:11px;text-transform:uppercase;letter-spacing:.03em;color:#404040;color:color-mix(in srgb,var(--foreground,#171717) 80%,transparent);font-weight:700;background:var(--muted,#f7f7f7)}
thead .lab{border-top-color:transparent;background:var(--muted,#f7f7f7)}
.id{font-family:var(--font-mono,monospace);font-weight:800;color:var(--muted-foreground,#888);margin-right:6px}.n{font-weight:700;font-size:13px}
.off{opacity:.5}
.mut{color:var(--muted-foreground,#888)}.was{color:#dc2626}.now{color:#16a34a;font-weight:600}
.mono{font-family:var(--font-mono,monospace);font-size:11px;color:var(--muted-foreground,#777);overflow-wrap:anywhere;cursor:copy}.mono:hover{text-decoration:underline}
.src{font-size:11px;border:1px solid var(--border,#ddd);border-radius:4px;padding:0 5px;color:#3b82f6}
.bars{display:inline-flex;gap:2px;vertical-align:middle}.bars i{width:4px;height:10px;border-radius:1px;background:var(--border,#ccc)}
.bars i.on{background:var(--foreground,#171717)}.bars.gr i.on{background:#16a34a}
.sc{font-family:var(--font-mono,monospace);font-weight:700;margin-left:5px}
.dots{letter-spacing:2px;font-size:10px;white-space:nowrap}.dots s{text-decoration:none;color:var(--border,#ccc)}
.pill{padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap}
.p-do{background:#16a34a22;color:#16a34a}.p-later{background:#f59e0b22;color:#d97706}.p-no{background:#64748b22;color:#64748b}.p-any{background:#3b82f622;color:#3b82f6}
.flip tbody .lab{width:130px;min-width:130px;max-width:150px;font-size:13px;text-transform:none;letter-spacing:0;color:inherit;border-left:4px solid var(--border,#ddd)}
.flip thead .lab{width:130px;min-width:130px}.flip thead th{border-top-width:0}.flip thead .lab::before{content:none}
.foot{font-size:11px;color:var(--muted-foreground,#888);padding:6px 2px 0}"""
# A click on a path in a cell copies it. Orca opens no files from a picture (only http), file_links() prints the links.
COPY = """<script>document.addEventListener('click',function(e){var m=e.target.closest&&e.target.closest('.mono');if(!m)return;
var t=m.dataset.t||m.textContent,a=document.createElement('textarea');m.dataset.t=t;a.value=t;document.body.appendChild(a);a.select();
var ok=document.execCommand('copy');a.remove();m.textContent=ok?__DONE__:__FAILED__;setTimeout(function(){m.textContent=t},1200)})</script>"""


def copy_script(lang):
    def quoted(key):
        return json.dumps(say(lang, key), ensure_ascii=False).replace("<", "\\u003c")
    return COPY.replace("__DONE__", quoted("Copied")).replace("__FAILED__", quoted("Did not work: select it and press Ctrl+C"))

DASH = '<span class="mut">—</span>'


def esc(v):
    return html.escape(str(v), quote=True)


def is_empty(v):
    return v is None or str(v).strip() in ("", "—", "-")


def level(v, top):
    try:
        return max(0, min(top, int(float(v) + 0.5)))  # 2.5 → 3: round() would go to the even number
    except (TypeError, ValueError, OverflowError):
        raise SystemExit(f"Error: expected a number 0–{top}, got {v!r}")


def score_text(v, lang="en"):
    """The score as it was given: 4.5, not a rounded 5. Every language but English writes 4,5."""
    level(v, 5)
    return f"{max(0.0, min(5.0, float(v))):.1f}".replace(".0", "").replace(".", "." if lang in ("en", table_words.KEYS) else ",")


def bars(v, green=False):
    k = level(v, 5)
    cells = "".join(f'<i class="{"on" if i <= k else ""}"></i>' for i in range(1, 6))
    return f'<span class="bars{" gr" if green else ""}">{cells}</span>'


def dots(v):
    k = level(v, 3)
    return f'<span class="dots">{"●" * k}<s>{"●" * (3 - k)}</s></span>'


def cell(value, kind, off):
    if is_empty(value):
        return DASH
    if kind == "bars":
        return bars(value)
    if kind == "dots":
        return dots(value)
    if kind == "was":
        return f'<span class="was">{esc(value)}</span>'
    if kind == "now":  # green would mislead on an item that is not needed
        return f'<span class="{"mut" if off else "now"}">{esc(value)}</span>'
    if kind == "src":
        return f'<span class="src">{esc(value)}</span>'
    if kind == "mono":
        return f'<span class="mono">{esc(value)}</span>'
    return esc(value)


def verdict_style(verdict):
    if str(verdict) in VERDICTS:
        return VERDICTS[str(verdict)]
    return (str(verdict),) + ANY


def language_of(data):
    """The language of a markdown table is found while it is read; JSON tells it by its texts."""
    return data.get("lang") or table_words.language(table_words.texts(data))


def word(data, key):
    """A word of the page: as the person wrote it in the table, otherwise in the language of the table."""
    named = data.get("named")
    return named[key] if isinstance(named, dict) and key in named else say(language_of(data), key)


def title_of(data):
    t = data.get("title")
    return word(data, "Table") if is_empty(t) else str(t)


def verdict_text(r, lang="en"):
    """The decision in words: as the person wrote it, if they did."""
    return str(r.get("said") or say(lang, verdict_style(r["verdict"])[0]))


def collect(rows, data):
    """Checks the items and sorts their features: [(name, {number of the item: html})], kinds, is there a score."""
    lang = language_of(data)
    std = {k: {} for k in ("In short", "Decision", "AI rating", "Why")}
    extra, order, notes, kinds, strips = {}, [], {}, set(), []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise SystemExit(f"Error: item {i + 1} must be an object {{ ... }}, not {r!r}")
        off = r.get("verdict") == "no"
        strip = NO_STRIP
        if not is_empty(r.get("desc")):
            std["In short"][i] = esc(r["desc"])
        if not is_empty(r.get("verdict")):
            _, cls, strip = verdict_style(r["verdict"])
            std["Decision"][i] = f'<span class="pill {cls}">{esc(verdict_text(r, lang))}</span>'
        if not is_empty(r.get("score")):
            std["AI rating"][i] = f'{bars(r["score"], green=True)}<span class="sc">{score_text(r["score"], lang)}/5</span>'
        if not is_empty(r.get("why")):
            std["Why"][i] = esc(r["why"])
        strips.append(strip)
        fields = r.get("fields") or []
        if not isinstance(fields, list):
            raise SystemExit(f"Error: fields of item {i + 1} must be a list")
        for f in fields:
            if not isinstance(f, (list, tuple)) or len(f) < 2:
                raise SystemExit(f"Error: a feature of item {i + 1} must be [name, value, kind]: {f!r}")
            kind = f[2] if len(f) > 2 else ""
            if not isinstance(kind, str):
                raise SystemExit(f"Error: the kind of a feature of item {i + 1} must be a word (was, now, bars…): {kind!r}")
            label = str(f[0])
            if label not in extra:
                extra[label] = {}
                order.append(label)
            kinds.add(kind)
            extra[label][i] = cell(f[1], kind, off)
        if not is_empty(r.get("note")):
            notes[i] = f'<span class="mut">{esc(r["note"])}</span>'
    lines = [(word(data, k), v) for k, v in std.items() if v] + [(k, extra[k]) for k in order]
    if notes:
        lines.append((word(data, "Note"), notes))
    return lines, kinds, bool(std["AI rating"]), strips


def render(data, flip=False):
    if not isinstance(data, dict):
        raise SystemExit("Error: the JSON must be an object { ... }")
    rows = data.get("rows") or []
    if not isinstance(rows, list) or not rows:
        raise SystemExit("Error: the JSON has no list rows")
    lang = language_of(data)
    lines, kinds, has_score, strips = collect(rows, data)
    offs = [isinstance(r, dict) and r.get("verdict") == "no" for r in rows]

    def td(i, inner):
        return f'<td{" class=off" if offs[i] else ""}>{inner}</td>'

    def name_of(i):
        return f'<span class="id">{i + 1}</span><span class="n">{esc(rows[i].get("name", "")) or DASH}</span>'

    head = "".join(
        f'<th{" class=off" if offs[i] else ""} style="border-top-color:{strips[i]}">{name_of(i)}</th>'
        for i in range(len(rows)))
    body = "".join(
        f'<tr><th class="lab">{esc(label)}</th>{"".join(td(i, vals.get(i, DASH)) for i in range(len(rows)))}</tr>'
        for label, vals in lines)
    if flip:  # the same cells, an item is a row; the colour of the decision is a stripe on the left
        head = "".join(f'<th>{esc(label)}</th>' for label, _ in lines)
        body = "".join(
            f'<tr><th class="lab" style="border-left-color:{strips[i]}">'
            f'{"<div class=off>" if offs[i] else "<div>"}{name_of(i)}</div></th>'
            f'{"".join(td(i, vals.get(i, DASH)) for _, vals in lines)}</tr>' for i in range(len(rows)))
    table = (f'<div class="scroll{" flip" if flip else ""}"><table><thead><tr><th class="lab"></th>{head}</tr></thead>'
             f'<tbody>{body}</tbody></table></div>')

    ans = ""
    if not is_empty(data.get("answer")):
        a = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(data["answer"]))
        ans = f'<div class="ans"><span class="ai">{esc(say(lang, "AI"))}</span>{a}</div>'
    foot = data.get("foot") or ""
    if not foot:
        parts = ["AI rating: from 1 to 5"] if has_score else []
        if "bars" in kinds:
            parts.append("black bars — 1–5")
        if "dots" in kinds:
            parts.append("● little · ●●● a lot")
        if any(isinstance(r, dict) and not is_empty(r.get("verdict")) for r in rows):
            parts.append("the stripe to the left of an item — the decision" if flip else "the stripe above an item — the decision")
        foot = " · ".join(say(lang, p) for p in parts) + "." if parts else ""
    meta = f'<div class="meta">{esc(data["meta"])}</div>' if not is_empty(data.get("meta")) else ""
    foot_html = f'<div class="foot">{esc(foot)}</div>' if foot else ""  # no nested f-strings: Python before 3.12
    return (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<style>{CSS}{table_theme.current_css("wide", lang) if table_theme else ""}</style></head><body>{meta}<h3>{esc(title_of(data))}</h3>'
            f'{ans}{table}{foot_html}{copy_script(lang) if "mono" in kinds else ""}</body></html>')


# A drive is one capital letter that is not part of a word ("A:", but not "Note:"), then a path and a control sign.
BROKEN_PATH = re.compile(r"(?<![A-Za-z])[A-Z]:(?:\\[^\s\"]*)?[\t\r\b\f\n]")


def path_broken(obj):
    """True if a text looks like a Windows path where "\\n", "\\t" or "\\b" turned into control signs."""
    if isinstance(obj, str):
        return bool(BROKEN_PATH.search(obj))
    if isinstance(obj, dict):
        return any(path_broken(v) for v in obj.values())
    if isinstance(obj, list):
        return any(path_broken(v) for v in obj)
    return False


# ---------- Markdown input: the same table the AI would write into an answer (features in rows, items in columns) ----------
LABELS = ("In short", "Decision", "AI rating", "Why", "Note", "Before", "After (will be)", "Source")


def known_words(lang):
    """What is recognised in a table of this language: (names of features, decisions), both {word: meaning}.

    English words are only text in a table with Cyrillic headings; a table with Latin letters may keep the English words of rules/tables.md."""
    langs = {"en": ("en",), "ru": ("ru",)}.get(lang, ("ru", lang) if lang in table_words.CYRILLIC_LANGUAGES else ("en", lang))
    labels, verdicts = {}, {}
    for one in langs:
        labels.update({say(one, key).lower(): key for key in LABELS})
        verdicts.update({say(one, name).lower(): code for code, (name, _, _) in VERDICTS.items()})
        for alias, meaning in table_words.DATA["aliases"].get(one, {}).items():
            (verdicts if meaning in VERDICTS else labels)[alias] = meaning
    return labels, verdicts


def out_of(lang):
    """How "4 of 5" is written: "/", the word of the language and "of" in a table with Latin letters."""
    words = ["/", say(lang, "of (score)")] + ([] if lang in table_words.CYRILLIC_LANGUAGES else ["(?:out )?of"])
    return "(?:" + "|".join(words) + ")"


EMOJI = {"do": "🟢", "done": "🟢", "later": "🟡", "part": "🟡", "no": "⚪"}


def md_cells(line):
    """The cells of "| a | b |"; "\\|" inside a cell is a plain bar."""
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def md_plain(v):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", v).strip()


def md_verdict_words(v):
    return re.sub(r"^\W+|\W+$", "", md_plain(v)).strip()  # without 🟢, brackets, a full stop


def md_score(v, lang="en"):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*" + out_of(lang) + r"\s*5", v)
    if m:
        return float(m.group(1).replace(",", "."))
    if re.search(r"[▮■★⭐]", v):
        return len(re.findall(r"[▮■★⭐]", v))
    m = re.fullmatch(r"[0-5](?:[.,]\d+)?", md_plain(v))
    return float(m.group().replace(",", ".")) if m else None


def md_field(label, v, key="", lang="en"):
    """[name, value, kind] by the look of the value: ▮▮▯ — bars, ●○ — dots, `x` — a path."""
    kind = {"Before": "was", "After (will be)": "now"}.get(key, "")
    if is_empty(v):
        return [label, None, kind]
    if kind:
        return [label, md_plain(v), kind]
    if re.fullmatch(r"[▮▯■□]+(\s*\d+(?:[.,]\d+)?\s*" + out_of(lang) + r"\s*5)?", v):
        return [label, len(re.findall(r"[▮■]", v)), "bars"]
    if re.fullmatch(r"[●○]+", v):
        return [label, v.count("●"), "dots"]
    if re.fullmatch(r"`[^`]+`", v):
        return [label, v[1:-1], "mono"]
    if key == "Source":
        return [label, md_plain(v), "src"]
    return [label, md_plain(v), ""]


def parse_markdown(text):
    title = answer = None
    table, after = [], []
    conclusion = r"^\*\*(?:" + "|".join(re.escape(w) for w in ["Conclusion", *table_words.DATA["words"].get("Conclusion", [])]) + r"):?\*\*:?"
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            table.append(s)
        elif table and s:
            after.append(s)
        elif not table and re.match(r"^#{1,6}\s+\S", s) and title is None:
            title = re.sub(r"^#{1,6}\s+", "", s)
        elif not table and re.match(conclusion, s) and answer is None:
            answer = re.sub(conclusion + r"\s*", "", s)
            answer = answer[:1].upper() + answer[1:]
    # The second line is a divider even with one dash ("|:-:|"); lower down one dash in a cell means "empty".
    table = [r for i, r in enumerate(table) if not all(re.fullmatch(r":?-+:?" if i == 1 else r":?-{2,}:?", c) for c in md_cells(r))]
    if len(table) < 2:
        raise SystemExit("Error: no table. It needs a line \"| Feature | 1. Item | … |\" and lines of features below")
    names = [re.sub(r"^\d+[.)]\s*", "", md_plain(c)) for c in md_cells(table[0])[1:]]
    n = len(names)
    rows = [{"name": nm, "fields": []} for nm in names]
    warn, lost = [], []
    heads = [md_plain(md_cells(line)[0]).rstrip(":").strip() for line in table]
    # The headings and the decisions tell the language, the names of the items do not.
    latin = known_words(table_words.language(""))[0]
    chosen = [c for h, line in zip(heads[1:], table[1:]) if latin.get(h.lower()) == "Decision" for c in md_cells(line)]
    basis = "\n".join(heads + chosen)
    if not table_words.CYRILLIC.search(basis) and not any(h.lower() in latin for h in heads[1:]):
        basis = text  # only features of their own: the whole text tells
    lang = table_words.language(basis)
    russian = lang in table_words.CYRILLIC_LANGUAGES
    labels, verdicts = known_words(lang)
    named = {} if russian else {**{labels[h.lower()]: h for h in heads[1:] if h.lower() in labels}, **({"Feature": heads[0]} if heads[0] else {})}
    for line in table[1:]:
        cells = md_cells(line)
        label = md_plain(cells[0]).rstrip(":").strip()
        key = labels.get(label.lower(), "")
        if len(cells) - 1 > n and any(c.strip() for c in cells[n + 1:]):
            warn.append(label)
        vals = (cells[1:] + [""] * n)[:n]
        for r, v in zip(rows, vals):
            if key == "In short":
                r["desc"] = None if is_empty(v) else md_plain(v)
            elif key == "Decision":
                written = md_verdict_words(v)
                code = verdicts.get(written.lower().replace("’", "'"))
                r["verdict"] = None if is_empty(v) else code or written or None
                r["said"] = written if code and not russian else None  # "Status" below "Decision" replaces the words too
            elif key == "AI rating":
                r["score"] = None if is_empty(v) else md_score(v, lang)
                if r["score"] is None and not is_empty(v):
                    lost.append(v)
            elif key == "Why":
                r["why"] = None if is_empty(v) else md_plain(v)
            elif key == "Note":
                r["note"] = None if is_empty(v) else md_plain(v)
            else:
                r["fields"].append(md_field(label, v, key, lang))
    if warn:
        print(f"WARNING: more cells than items in {', '.join(warn)}, the rest is left out. "
              "Write a bar \"|\" inside a cell as \"\\|\".")
    if lost:
        print(f"WARNING: the score is not shown, it must be a number from 0 to 5: {', '.join(lost)}.")
    return {"title": title, "answer": answer, "rows": rows, "foot": " ".join(after) or None, "lang": lang, "named": named}


def parse_json(text, src):
    fixed = False
    try:
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            # The Bash tool turns "\\" into "\": a path "Drive:\Claude" arrives as the invalid "\C".
            # Only the invalid single "\" are doubled (\C, \users), then it is read once more.
            if "Invalid \\escape" not in str(e) and "Invalid \\uXXXX escape" not in str(e):
                raise
            fixed = True
            return json.loads(re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: m.group(0) if m.group(1)[0] in '"\\/bfnrt'
                                     or len(m.group(1)) == 5 else "\\\\" + m.group(1), text, flags=re.S))
    except json.JSONDecodeError as e:
        hint = " (the place is counted after single \"\\\" were mended)" if fixed else ""
        raise SystemExit(f"Error: {src} is not JSON in UTF-8 ({e}){hint}. Write paths with \"/\".")


# ---------- Text output: for Codex, Claude Code, a messenger, where Orca pictures are not shown ----------
def md_value(value, kind):
    if is_empty(value):
        return "—"
    if kind == "bars":
        k = level(value, 5)
        return "▮" * k + "▯" * (5 - k)
    if kind == "dots":
        k = level(value, 3)
        return "●" * k + "○" * (3 - k)
    if kind == "mono":
        return f"`{value}`"
    return str(value)


def text_lines(r, lang="en"):
    """Pairs (feature, value) of an item, in the order of the picture."""
    out = [("In short", r.get("desc"))]
    v = r.get("verdict")
    if not is_empty(v):
        out.append(("Decision", f"{EMOJI.get(str(v), '🔵')} {verdict_text(r, lang)}"))
    if not is_empty(r.get("score")):
        k = level(r["score"], 5)
        out.append(("AI rating", f"{'▮' * k}{'▯' * (5 - k)} {score_text(r['score'], lang)}/5"))
    out.append(("Why", r.get("why")))
    for f in r.get("fields") or []:
        out.append((OWN + str(f[0]), md_value(f[1], f[2] if len(f) > 2 else "")))
    out.append(("Note", r.get("note")))
    return [(k, "—" if is_empty(v) else str(v)) for k, v in out]


OWN = "\0"  # marks a feature the person named: it is shown as written, even if it reads like a word of the program


def to_text(data, blocks=False, flip=False):
    rows = [r for r in data["rows"] if isinstance(r, dict)]
    lang = language_of(data)

    def name(k):
        return k[1:] if k.startswith(OWN) else word(data, k)
    per = [dict(text_lines(r, lang)) for r in rows]
    fixed_top, fixed_end = ["In short", "Decision", "AI rating", "Why"], ["Note"]
    labels = list(fixed_top)  # the order of the picture: the main features, their own, the note
    for p in per:
        labels += [k for k in p if k not in labels and k not in fixed_end]
    labels += fixed_end
    labels = [k for k in labels if any(p.get(k, "—") != "—" for p in per)]  # empty features are not shown
    head = [f"### {title_of(data)}"]
    if not is_empty(data.get("answer")):
        head.append(f"**{name('Conclusion')}:** {data['answer']}")
    cellx = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    if flip and not blocks and len(labels) <= 5:
        body = [f"| {name('Item')} | " + " | ".join(cellx(name(k)) for k in labels) + " |", "|---" * (len(labels) + 1) + "|"]
        body += [f"| {i}. {cellx(r.get('name', '—'))} | " + " | ".join(cellx(p.get(k, "—")) for k in labels) + " |"
                 for i, (r, p) in enumerate(zip(rows, per), 1)]
    elif flip or blocks or len(rows) > 5:  # more than 5 items do not fit the width: a block for each
        body = []
        for i, (r, p) in enumerate(zip(rows, per), 1):
            top = " · ".join(x for x in (p.get("Decision", "—"), name("AI") + " " + p["AI rating"] if "AI rating" in p else "—") if x != "—")
            body.append(f"**{i}. {r.get('name', '—')}**" + (f" — {top}" if top else ""))
            body += [f"- {name(k)}: {p.get(k, '—')}" for k in labels if k not in ("Decision", "AI rating") and p.get(k, "—") != "—"]
            body.append("")
    else:
        body = [f"| {name('Feature')} | " + " | ".join(f"{i}. {cellx(r.get('name', '—'))}" for i, r in enumerate(rows, 1)) + " |",
                "|---" * (len(rows) + 1) + "|"]
        body += [f"| {name(k)} | " + " | ".join(cellx(p.get(k, "—")) for p in per) + " |" for k in labels]
    foot = [str(data["foot"])] if not is_empty(data.get("foot")) else []
    return "\n".join(head + [""] + body + ([""] + foot if foot else [])).strip()


def file_links(data):
    """Links to the files named in cells with a path: a click in the Orca chat opens them. Only full paths that exist."""
    out = {}
    for r in data["rows"]:
        for f in r.get("fields") or []:
            if len(f) > 2 and f[2] == "mono" and re.match(r"[A-Za-z]:[\\/]|/(?!/)", str(f[1])):
                p = Path(str(f[1]))
                try:
                    if p.is_absolute() and p.exists():
                        out[p.as_uri()] = re.sub(r"([\\\[\]`*_<>])", r"\\\1", p.name or str(p))
                except (OSError, ValueError):
                    continue
    return " · ".join(f"[{name}](<{uri}>)" for uri, name in out.items())


def publish(page, title, open_browser=False, prefix="table"):
    """Saves the HTML to ORCA_CHAT_SCRATCH_DIR (or the folder out next to the program) and prints the line ::orca-visual.
    All table programs use it. Returns ORCA_CHAT_SCRATCH_DIR (None outside Orca)."""
    scratch = os.environ.get("ORCA_CHAT_SCRATCH_DIR")
    folder = Path(scratch) if scratch else Path(__file__).with_name("out")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    path, k = folder / f"{prefix}-{stamp}.html", 1
    while path.exists():  # two runs within a second do not overwrite each other
        k += 1
        path = folder / f"{prefix}-{stamp}-{k}.html"
    path.write_text(page, encoding="utf-8")
    title = re.sub(r"\s+", " ", title).replace('"', "'").replace("\\", "/").replace("{", "(").replace("}", ")")
    print(f"saved: {path}")
    if open_browser:  # the full look in the browser, for programs without Orca pictures
        try:
            os.startfile(str(path)) if hasattr(os, "startfile") else __import__("webbrowser").open(path.as_uri())
            print("Opened in the browser.")
        except OSError as e:
            print(f"WARNING: the browser did not open ({e}). Open the file by the path above.")
    if scratch:
        print(f'::orca-visual{{file="{path.name}" title="{title}"}}')
    else:
        print("WARNING: this is not an Orca chat, a picture is not shown here. Put the text below into the answer unchanged.")
    return scratch


def main():
    args = [a for a in sys.argv[1:] if a not in ("--open", "--text", "--blocks", "--flip")]
    flags = set(sys.argv[1:]) - set(args)
    if len(args) != 1:
        raise SystemExit("Usage: python -I wide_table.py [--open] [--text] [--blocks] [--flip] <file | ->  "
                         "(\"-\" — the data stands in the command: <<'EOF' … EOF)")
    # "-" — the data comes from the command (stdin): one call instead of three, no temporary file.
    from_stdin = args[0] == "-"
    src = "the data of the command" if from_stdin else f"the file {args[0]}"
    if from_stdin and (sys.stdin is None or sys.stdin.isatty()):
        raise SystemExit("Error: \"-\" needs data from the command (<<'EOF' … EOF or @' … '@ | …)")
    try:  # utf-8-sig: PowerShell 5.1 writes a BOM
        raw = sys.stdin.buffer.read() if from_stdin else Path(args[0]).read_bytes()
        text = raw.decode("utf-8-sig")
    except FileNotFoundError:
        raise SystemExit(f"Error: no file {args[0]}")
    except OSError as e:
        raise SystemExit(f"Error: cannot read {src} ({e.strerror or e})")
    except UnicodeDecodeError as e:
        raise SystemExit(f"Error: {src} is not UTF-8 ({e})")
    if not text.strip():
        raise SystemExit(f"Error: {src} is empty, there is no data")
    # It begins with "{" — JSON; otherwise a markdown table (cheaper: ≈20% fewer tokens).
    data = parse_json(text, src) if text.lstrip().startswith("{") else parse_markdown(text)
    if path_broken(data):
        print("WARNING: it looks as if \"\\n\", \"\\t\" or \"\\b\" in a path became a line break or a tab. "
              "Write paths with \"/\" and start again.")
    scratch = publish(render(data, flip="--flip" in flags), title_of(data), "--open" in flags)
    links = file_links(data) if scratch else ""
    if links:
        print(f"\n{say(language_of(data), 'Files')}: {links}")
    if not scratch or "--text" in flags or "--blocks" in flags:
        print("----- TEXT FOR THE ANSWER -----")
        print(to_text(data, blocks="--blocks" in flags, flip="--flip" in flags))


if __name__ == "__main__":
    main()
