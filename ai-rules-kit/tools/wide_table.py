"""«Таблица-сравнение» -> HTML для чата Orca. Общая для всех ИИ (Claude, Codex, Gemini).

Вид — сравнение, как в магазине: пункты стоят рядом по горизонтали (каждый — свой столбец),
графы (Суть, Решение, Оценка ИИ, Почему, …) — строками сверху вниз, подписи — в серой колонке слева.
Над каждым пунктом — цветная полоса по решению. Все клетки в рамке, между ними линии.
Много пунктов — таблица прокручивается вбок, колонка подписей стоит на месте.

Данные: markdown-таблица (дешевле, ≈на 20% меньше токенов) или JSON (начинается с «{»).
  Markdown — графы строками, пункты столбцами: «| Графа | 1. А | 2. Б |», ниже «| Суть | … | … |» и т. д.
  Английские графы и решения из rules/tables.md («What it is», «Decision», «Do it») узнаются так же, слова остаются как написаны.
  Перед таблицей можно «### Заголовок» и «**Вывод:** …», после — подпись. Подробно — rules/tables.md.
Вне Orca (нет ORCA_CHAT_SCRATCH_DIR) печатает текст для ответа; --open — открыть в браузере,
--text — ещё и текст в Orca, --blocks — текст блоками по пункту.
Запуск (лучше — один вызов, данные прямо в команде, «закрытый» heredoc с кавычками):
  Bash:        python -I wide_table.py - <<'EOF'
               { …JSON… } или markdown-таблица
               EOF
  PowerShell:  $OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); @'
               { …JSON… }
               '@ | python -I wide_table.py -
               (без этого PowerShell 5.1 заменит русские буквы на «?»)
  Пути в данных — всегда через «/» (в Bash «\\» становится «\», а «\n» «\t» в пути портят текст).
Запасной способ: python -I wide_table.py <данные.json>
Пишет HTML в ORCA_CHAT_SCRATCH_DIR (иначе в папку out рядом) и печатает строку ::orca-visual.

Формат JSON (UTF-8, BOM тоже можно):
{
  "title": "Заголовок", "meta": "необязательно: тема · дата",
  "answer": "вывод ИИ одной строкой; **жирное** выделяется зелёным",
  "rows": [
    {"name": "Название", "desc": "суть одной строкой",
     "verdict": "do|later|no|done|part" или любой текст,
     "score": 1-5, "why": "почему такая оценка",
     "fields": [["Было", "...", "was"], ["Станет", "...", "now"],
                ["Экономия", 4, "bars"], ["Сложность", 1, "dots"],
                ["Источник", "docs/costs", "src"], ["Где", "video.txt", "mono"],
                ["Подпись", "обычный текст"]],
     "note": "необязательно"}
  ],
  "foot": "необязательно: как оценивал"
}
Порядок строк-граф: Суть, Решение, Оценка ИИ, Почему, затем подписи из fields (в порядке
первого появления), затем Заметка. У пункта нет графы — в клетке «—».
Виды графы: was (красный), now (зелёный), bars (1-5 полосок), dots (1-3 точки),
src (рамка-ссылка), mono (моноширинный), без вида — обычный текст. Пусто/None -> «—».
"""
import html
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # под python -I папка скрипта не в пути
try:
    import table_theme  # вид, который выбрал человек (table_theme.json)
except ImportError:  # программу скопировали отдельно — прежний вид
    table_theme = None

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

VERDICTS = {  # код: (текст, класс метки, цвет полосы)
    "do": ("Делать", "p-do", "#16a34a"), "later": ("Позже", "p-later", "#f59e0b"),
    "no": ("Не нужно", "p-no", "#94a3b8"), "done": ("Сделано", "p-do", "#16a34a"),
    "part": ("Частично", "p-later", "#f59e0b"),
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
.mono{font-family:var(--font-mono,monospace);font-size:11px;color:var(--muted-foreground,#777);overflow-wrap:anywhere}
.src{font-size:11px;border:1px solid var(--border,#ddd);border-radius:4px;padding:0 5px;color:#3b82f6}
.bars{display:inline-flex;gap:2px;vertical-align:middle}.bars i{width:4px;height:10px;border-radius:1px;background:var(--border,#ccc)}
.bars i.on{background:var(--foreground,#171717)}.bars.gr i.on{background:#16a34a}
.sc{font-family:var(--font-mono,monospace);font-weight:700;margin-left:5px}
.dots{letter-spacing:2px;font-size:10px;white-space:nowrap}.dots s{text-decoration:none;color:var(--border,#ccc)}
.pill{padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap}
.p-do{background:#16a34a22;color:#16a34a}.p-later{background:#f59e0b22;color:#d97706}.p-no{background:#64748b22;color:#64748b}.p-any{background:#3b82f622;color:#3b82f6}
.foot{font-size:11px;color:var(--muted-foreground,#888);padding:6px 2px 0}"""

DASH = '<span class="mut">—</span>'


def esc(v):
    return html.escape(str(v), quote=True)


def is_empty(v):
    return v is None or str(v).strip() in ("", "—", "-")


def level(v, top):
    try:
        return max(0, min(top, int(float(v) + 0.5)))  # 2,5 → 3: round() округлил бы до чётного
    except (TypeError, ValueError, OverflowError):
        raise SystemExit(f"Ошибка: ждал число 0–{top}, получил {v!r}")


def score_text(v, words=None):
    """Оценка цифрами — как поставили: 4,5, а не округлённые 5. В английской таблице — 4.5."""
    level(v, 5)
    return f"{max(0.0, min(5.0, float(v))):.1f}".replace(".0", "").replace(".", "." if words else ",")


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
    if kind == "now":  # у пункта «Не нужно» зелёный вводил бы в заблуждение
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


def words_of(data):
    """Слова английской таблицы: {русское слово программы: слово на странице}. У русской таблицы пусто."""
    words = data.get("words")
    return words if isinstance(words, dict) else {}


def title_of(data):
    t = data.get("title")
    return words_of(data).get("Таблица", "Таблица") if is_empty(t) else str(t)


def verdict_text(r):
    """Решение словами: у английской таблицы — как написал человек."""
    return str(r.get("said") or verdict_style(r["verdict"])[0])


def collect(rows, words=None):
    """Проверяет пункты и раскладывает их графы: [(подпись, {№ пункта: html})], виды, есть ли оценка."""
    std = {k: {} for k in ("Суть", "Решение", "Оценка ИИ", "Почему")}
    extra, order, notes, kinds, strips = {}, [], {}, set(), []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise SystemExit(f"Ошибка: пункт {i + 1} должен быть объектом {{ ... }}, а не {r!r}")
        off = r.get("verdict") == "no"
        strip = NO_STRIP
        if not is_empty(r.get("desc")):
            std["Суть"][i] = esc(r["desc"])
        if not is_empty(r.get("verdict")):
            _, cls, strip = verdict_style(r["verdict"])
            std["Решение"][i] = f'<span class="pill {cls}">{esc(verdict_text(r))}</span>'
        if not is_empty(r.get("score")):
            std["Оценка ИИ"][i] = f'{bars(r["score"], green=True)}<span class="sc">{score_text(r["score"], words)}/5</span>'
        if not is_empty(r.get("why")):
            std["Почему"][i] = esc(r["why"])
        strips.append(strip)
        fields = r.get("fields") or []
        if not isinstance(fields, list):
            raise SystemExit(f"Ошибка: fields в пункте {i + 1} должен быть списком")
        for f in fields:
            if not isinstance(f, (list, tuple)) or len(f) < 2:
                raise SystemExit(f"Ошибка: графа в пункте {i + 1} должна быть [подпись, значение, вид]: {f!r}")
            kind = f[2] if len(f) > 2 else ""
            if not isinstance(kind, str):
                raise SystemExit(f"Ошибка: вид графы в пункте {i + 1} должен быть словом (was, now, bars…): {kind!r}")
            label = str(f[0])
            if label not in extra:
                extra[label] = {}
                order.append(label)
            kinds.add(kind)
            extra[label][i] = cell(f[1], kind, off)
        if not is_empty(r.get("note")):
            notes[i] = f'<span class="mut">{esc(r["note"])}</span>'
    said = (words or {}).get
    lines = [(said(k, k), v) for k, v in std.items() if v] + [(k, extra[k]) for k in order]
    if notes:
        lines.append((said("Заметка", "Заметка"), notes))
    return lines, kinds, bool(std["Оценка ИИ"]), strips


def render(data):
    if not isinstance(data, dict):
        raise SystemExit("Ошибка: JSON должен быть объектом { ... }")
    rows = data.get("rows") or []
    if not isinstance(rows, list) or not rows:
        raise SystemExit("Ошибка: в JSON нет списка rows")
    words = words_of(data)
    lines, kinds, has_score, strips = collect(rows, words)
    offs = [isinstance(r, dict) and r.get("verdict") == "no" for r in rows]

    def td(i, inner):
        return f'<td{" class=off" if offs[i] else ""}>{inner}</td>'

    head = "".join(
        f'<th{" class=off" if offs[i] else ""} style="border-top-color:{strips[i]}">'
        f'<span class="id">{i + 1}</span><span class="n">{esc(r.get("name", "")) or DASH}</span></th>'
        for i, r in enumerate(rows))
    body = "".join(
        f'<tr><th class="lab">{esc(label)}</th>{"".join(td(i, vals.get(i, DASH)) for i in range(len(rows)))}</tr>'
        for label, vals in lines)
    table = (f'<div class="scroll"><table><thead><tr><th class="lab"></th>{head}</tr></thead>'
             f'<tbody>{body}</tbody></table></div>')

    ans = ""
    if not is_empty(data.get("answer")):
        a = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(data["answer"]))
        ans = f'<div class="ans"><span class="ai">{esc(words.get("ИИ", "ИИ"))}</span>{a}</div>'
    foot = data.get("foot") or ""
    if not foot:
        parts = ["Оценка ИИ — от 1 до 5"] if has_score else []
        if "bars" in kinds:
            parts.append("чёрные полоски — 1–5")
        if "dots" in kinds:
            parts.append("● мало · ●●● много")
        if any(isinstance(r, dict) and not is_empty(r.get("verdict")) for r in rows):
            parts.append("полоса над пунктом — решение")
        foot = " · ".join(words.get(p, p) for p in parts) + "." if parts else ""
    meta = f'<div class="meta">{esc(data["meta"])}</div>' if not is_empty(data.get("meta")) else ""
    foot_html = f'<div class="foot">{esc(foot)}</div>' if foot else ""  # без вложенных f-строк: Python до 3.12
    return (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<style>{CSS}{table_theme.current_css("wide") if table_theme else ""}</style></head><body>{meta}<h3>{esc(title_of(data))}</h3>'
            f'{ans}{table}{foot_html}</body></html>')


# Диск — одна заглавная буква, не часть слова («A:», но не «Note:»), потом путь и управляющий знак.
BROKEN_PATH = re.compile(r"(?<![A-Za-z])[A-Z]:(?:\\[^\s\"]*)?[\t\r\b\f\n]")


def path_broken(obj):
    """True, если в строке похоже путь Windows, где «\\n» «\\t» «\\b» превратились в управляющие знаки."""
    if isinstance(obj, str):
        return bool(BROKEN_PATH.search(obj))
    if isinstance(obj, dict):
        return any(path_broken(v) for v in obj.values())
    if isinstance(obj, list):
        return any(path_broken(v) for v in obj)
    return False


# ---------- Ввод markdown: та же таблица, что ИИ написал бы в ответ (графы строками, пункты столбцами) ----------
MD_VERDICTS = {"делать": "do", "позже": "later", "не нужно": "no", "не делать": "no", "сделано": "done",
               "готово": "done", "частично": "part"}
# Английская таблица из rules/tables.md: слова узнаются, а на странице остаются такими, как их написали.
EN_VERDICTS = {"do it": "do", "do": "do", "later": "later", "not needed": "no", "do not do": "no", "don't do": "no", "don't do it": "no",
               "done": "done", "partly": "part", "partially": "part"}
EN_LABELS = {"what it is": "Суть", "decision": "Решение", "status": "Решение", "ai score": "Оценка ИИ", "ai score (1–5)": "Оценка ИИ",
             "ai score (1-5)": "Оценка ИИ", "score": "Оценка ИИ", "why": "Почему", "note": "Заметка", "before": "Было", "after": "Станет", "source": "Источник"}
EN_WORDS = {"Таблица": "Table", "Вывод": "Conclusion", "Графа": "Feature", "ИИ": "AI", "Оценка ИИ — от 1 до 5": "AI score — from 1 to 5",
            "чёрные полоски — 1–5": "black bars — 1–5", "● мало · ●●● много": "● little · ●●● a lot", "полоса над пунктом — решение": "the stripe above an item — the decision"}
EMOJI = {"do": "🟢", "done": "🟢", "later": "🟡", "part": "🟡", "no": "⚪"}


def md_cells(line):
    """Клетки строки «| a | b |»; «\\|» внутри клетки — обычная черта."""
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def md_plain(v):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", v).strip()


def md_verdict_words(v):
    return re.sub(r"^[^\wА-Яа-яЁё]+|[^\wА-Яа-яЁё]+$", "", md_plain(v)).strip()  # убрать 🟢, скобки, точку


def en_verdict(v):
    return EN_VERDICTS.get(md_verdict_words(v).lower().replace("’", "'"))


def md_verdict(v):
    t = md_verdict_words(v)
    return MD_VERDICTS.get(t.lower()) or t or None


def md_score(v, english=False):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:/|из" + ("|(?:out )?of" if english else "") + r")\s*5", v)
    if m:
        return float(m.group(1).replace(",", "."))
    if re.search(r"[▮■★⭐]", v):
        return len(re.findall(r"[▮■★⭐]", v))
    m = re.fullmatch(r"[0-5](?:[.,]\d+)?", md_plain(v))
    return float(m.group().replace(",", ".")) if m else None


def md_field(label, v, low=None, english=False):
    """[подпись, значение, вид] по виду значения: ▮▮▯ — полоски, ●○ — точки, `x` — путь."""
    low = low or label.lower()
    if is_empty(v):
        return [label, None, "was" if low == "было" else "now" if low == "станет" else ""]
    if low == "было":
        return [label, md_plain(v), "was"]
    if low == "станет":
        return [label, md_plain(v), "now"]
    if re.fullmatch(r"[▮▯■□]+(\s*\d+(?:[.,]\d+)?\s*(/|из" + ("|(out )?of" if english else "") + r")\s*5)?", v):
        return [label, len(re.findall(r"[▮■]", v)), "bars"]
    if re.fullmatch(r"[●○]+", v):
        return [label, v.count("●"), "dots"]
    if re.fullmatch(r"`[^`]+`", v):
        return [label, v[1:-1], "mono"]
    if low == "источник":
        return [label, md_plain(v), "src"]
    return [label, md_plain(v), ""]


def parse_markdown(text):
    title = answer = None
    words = {}
    table, after = [], []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|"):
            table.append(s)
        elif table and s:
            after.append(s)
        elif not table and re.match(r"^#{1,6}\s+\S", s) and title is None:
            title = re.sub(r"^#{1,6}\s+", "", s)
        elif not table and re.match(r"^\*\*(Вывод|Conclusion):?\*\*:?", s) and answer is None:
            answer = re.sub(r"^\*\*(Вывод|Conclusion):?\*\*:?\s*", "", s)
            answer = answer[:1].upper() + answer[1:]
    # Вторая строка — разделитель и с одной чертой («|:-:|»); ниже одна черта в клетке значит «пусто».
    table = [r for i, r in enumerate(table) if not all(re.fullmatch(r":?-+:?" if i == 1 else r":?-{2,}:?", c) for c in md_cells(r))]
    if len(table) < 2:
        raise SystemExit("Ошибка: нет таблицы — нужна строка «| Графа | 1. Пункт | … |» и строки граф ниже")
    names = [re.sub(r"^\d+[.)]\s*", "", md_plain(c)) for c in md_cells(table[0])[1:]]
    n = len(names)
    rows = [{"name": nm, "fields": []} for nm in names]
    warn, lost = [], []
    heads = [md_plain(md_cells(line)[0]).rstrip(":").strip() for line in table]
    # В таблице с русскими графами английские слова — обычный текст, вид прежний.
    chosen = [c for h, line in zip(heads[1:], table[1:]) if EN_LABELS.get(h.lower()) == "Решение" for c in md_cells(line)]
    english = not re.search("[А-Яа-яЁё]", "".join(heads + chosen))
    known = {EN_LABELS[h.lower()]: h for h in heads[1:] if h.lower() in EN_LABELS} if english else {}
    if known or not re.search("[А-Яа-яЁё]", text):  # свои графы без единой русской буквы — тоже не русская таблица
        words = {**EN_WORDS, **known, "Графа": heads[0] or EN_WORDS["Графа"]}
    for line in table[1:]:
        cells = md_cells(line)
        label = md_plain(cells[0]).rstrip(":").strip()
        low = (EN_LABELS.get(label.lower(), label) if english else label).lower()
        if len(cells) - 1 > n and any(c.strip() for c in cells[n + 1:]):
            warn.append(label)
        vals = (cells[1:] + [""] * n)[:n]
        for r, v in zip(rows, vals):
            if low == "суть":
                r["desc"] = None if is_empty(v) else md_plain(v)
            elif low in ("решение", "статус"):
                code = en_verdict(v) if english else None
                r["verdict"] = None if is_empty(v) else code or md_verdict(v)
                r["said"] = md_verdict_words(v) if code else None  # «Status» ниже «Decision» заменяет и слова
            elif low in ("оценка", "оценка ии", "оценка ии (1–5)", "оценка ии (1-5)"):
                r["score"] = None if is_empty(v) else md_score(v, english)
                if r["score"] is None and not is_empty(v):
                    lost.append(v)
            elif low == "почему":
                r["why"] = None if is_empty(v) else md_plain(v)
            elif low == "заметка":
                r["note"] = None if is_empty(v) else md_plain(v)
            else:
                r["fields"].append(md_field(label, v, low, english))
    if warn:
        print(f"ВНИМАНИЕ: в графах {', '.join(warn)} клеток больше, чем пунктов — лишнее отброшено. "
              "Черту «|» внутри клетки пиши как «\\|».")
    if lost:
        print(f"ВНИМАНИЕ: оценка не показана, нужно число от 0 до 5: {', '.join(lost)}.")
    return {"title": title, "answer": answer, "rows": rows, "foot": " ".join(after) or None, "words": words}


def parse_json(text, src):
    fixed = False
    try:
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            # Инструмент Bash превращает «\\» в «\»: путь «Диск:\Claude» приходит как недопустимый «\C».
            # Удваиваем только недопустимые одиночные «\» (\C, \Т, \users) и пробуем ещё раз.
            if "Invalid \\escape" not in str(e) and "Invalid \\uXXXX escape" not in str(e):
                raise
            fixed = True
            return json.loads(re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: m.group(0) if m.group(1)[0] in '"\\/bfnrt'
                                     or len(m.group(1)) == 5 else "\\\\" + m.group(1), text, flags=re.S))
    except json.JSONDecodeError as e:
        hint = " (место — после исправления одиночных «\\»)" if fixed else ""
        raise SystemExit(f"Ошибка: {src} — не JSON в UTF-8 ({e}){hint}. Пути пиши через «/».")


# ---------- Вывод текстом: для Codex, Claude Code, Telegram — где нет картинок Orca ----------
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


def text_lines(r, words=None):
    """Пары (графа, значение) пункта — в том же порядке, что и в картинке."""
    out = [("Суть", r.get("desc"))]
    v = r.get("verdict")
    if not is_empty(v):
        out.append(("Решение", f"{EMOJI.get(str(v), '🔵')} {verdict_text(r)}"))
    if not is_empty(r.get("score")):
        k = level(r["score"], 5)
        out.append(("Оценка ИИ", f"{'▮' * k}{'▯' * (5 - k)} {score_text(r['score'], words)}/5"))
    out.append(("Почему", r.get("why")))
    for f in r.get("fields") or []:
        out.append((str(f[0]), md_value(f[1], f[2] if len(f) > 2 else "")))
    out.append(("Заметка", r.get("note")))
    return [(k, "—" if is_empty(v) else str(v)) for k, v in out]


def to_text(data, blocks=False):
    rows = [r for r in data["rows"] if isinstance(r, dict)]
    words = words_of(data)

    def say(k):
        return words.get(k, k)
    per = [dict(text_lines(r, words)) for r in rows]
    fixed_top, fixed_end = ["Суть", "Решение", "Оценка ИИ", "Почему"], ["Заметка"]
    labels = list(fixed_top)  # порядок как в картинке: основные графы, свои графы, «Заметка»
    for p in per:
        labels += [k for k in p if k not in labels and k not in fixed_end]
    labels += fixed_end
    labels = [k for k in labels if any(p.get(k, "—") != "—" for p in per)]  # пустые графы не показываем
    head = [f"### {title_of(data)}"]
    if not is_empty(data.get("answer")):
        head.append(f"**{say('Вывод')}:** {data['answer']}")
    cellx = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    if blocks or len(rows) > 5:  # больше 5 пунктов не влезают в ширину — каждый пункт блоком
        body = []
        for i, (r, p) in enumerate(zip(rows, per), 1):
            top = " · ".join(x for x in (p.get("Решение", "—"), say("ИИ") + " " + p["Оценка ИИ"] if "Оценка ИИ" in p else "—") if x != "—")
            body.append(f"**{i}. {r.get('name', '—')}**" + (f" — {top}" if top else ""))
            body += [f"- {say(k)}: {p.get(k, '—')}" for k in labels if k not in ("Решение", "Оценка ИИ") and p.get(k, "—") != "—"]
            body.append("")
    else:
        body = [f"| {say('Графа')} | " + " | ".join(f"{i}. {cellx(r.get('name', '—'))}" for i, r in enumerate(rows, 1)) + " |",
                "|---" * (len(rows) + 1) + "|"]
        body += [f"| {say(k)} | " + " | ".join(cellx(p.get(k, "—")) for p in per) + " |" for k in labels]
    foot = [str(data["foot"])] if not is_empty(data.get("foot")) else []
    return "\n".join(head + [""] + body + ([""] + foot if foot else [])).strip()


def publish(page, title, open_browser=False, prefix="table"):
    """Сохранить HTML в ORCA_CHAT_SCRATCH_DIR (иначе в папку out рядом) и напечатать строку ::orca-visual.
    Общая для wide_table.py и compare_dashboard.py. Возвращает ORCA_CHAT_SCRATCH_DIR (или None вне Orca)."""
    scratch = os.environ.get("ORCA_CHAT_SCRATCH_DIR")
    folder = Path(scratch) if scratch else Path(__file__).with_name("out")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    path, k = folder / f"{prefix}-{stamp}.html", 1
    while path.exists():  # два запуска в одну секунду не затирают друг друга
        k += 1
        path = folder / f"{prefix}-{stamp}-{k}.html"
    path.write_text(page, encoding="utf-8")
    title = re.sub(r"\s+", " ", title).replace('"', "'").replace("\\", "/").replace("{", "(").replace("}", ")")
    print(f"saved: {path}")
    if open_browser:  # полный вид в браузере — для Codex и Claude Code без картинок Orca
        try:
            os.startfile(str(path)) if hasattr(os, "startfile") else __import__("webbrowser").open(path.as_uri())
            print("Открыл в браузере.")
        except OSError as e:
            print(f"ВНИМАНИЕ: браузер не открылся ({e}). Открой файл по пути выше.")
    if scratch:
        print(f'::orca-visual{{file="{path.name}" title="{title}"}}')
    else:
        print("ВНИМАНИЕ: это не чат Orca — картинка здесь не покажется. Вставь в ответ текст ниже без правок.")
    return scratch


def main():
    args = [a for a in sys.argv[1:] if a not in ("--open", "--text", "--blocks")]
    flags = set(sys.argv[1:]) - set(args)
    if len(args) != 1:
        raise SystemExit("Запуск: python -I wide_table.py [--open] [--text] [--blocks] <файл | ->  "
                         "(«-» — данные прямо в команде: <<'EOF' … EOF)")
    # «-» — данные прямо из команды (stdin): один вызов вместо трёх, временного файла нет.
    from_stdin = args[0] == "-"
    src = "данные из команды" if from_stdin else f"файл {args[0]}"
    if from_stdin and (sys.stdin is None or sys.stdin.isatty()):
        raise SystemExit("Ошибка: после «-» нужны данные из команды (<<'EOF' … EOF или @' … '@ | …)")
    try:  # utf-8-sig: PowerShell 5.1 пишет с BOM
        raw = sys.stdin.buffer.read() if from_stdin else Path(args[0]).read_bytes()
        text = raw.decode("utf-8-sig")
    except FileNotFoundError:
        raise SystemExit(f"Ошибка: нет файла {args[0]}")
    except OSError as e:
        raise SystemExit(f"Ошибка: не читается {src} ({e.strerror or e})")
    except UnicodeDecodeError as e:
        raise SystemExit(f"Ошибка: {src} — не UTF-8 ({e})")
    if not text.strip():
        raise SystemExit(f"Ошибка: {src} — пусто, нет данных")
    # Начинается с «{» — JSON; иначе — markdown-таблица (дешевле: ≈на 20% меньше токенов).
    data = parse_json(text, src) if text.lstrip().startswith("{") else parse_markdown(text)
    if path_broken(data):
        print("ВНИМАНИЕ: в пути похоже «\\n», «\\t» или «\\b» стали переводом строки или табуляцией. "
              "Пиши пути через «/» и запусти ещё раз.")
    scratch = publish(render(data), title_of(data), "--open" in flags)
    if not scratch or "--text" in flags or "--blocks" in flags:
        print("----- ТЕКСТ ДЛЯ ОТВЕТА -----")
        print(to_text(data, blocks="--blocks" in flags))


if __name__ == "__main__":
    main()
