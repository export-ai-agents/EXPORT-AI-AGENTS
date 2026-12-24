"""Ход работы (pipeline): одна строка, таблица, схема или подробный вид. Показывает, что было и что стало.

Данные — простые строки, по одной на шаг. Знак в начале — состояние:
  + готово   > сейчас   - потом   ? ждёт человека   ! мешает проблема
Два знака подряд — было и стало: «>+» значит «было сейчас, стало готово».
После «|» — кто делает.

  # Перенос сайта
  + Сделать копию | ИИ
  >+ Поднять новый сервер | ИИ
  -> Перенести страницы | ИИ
  ? Выбрать домен | вы
  - Проверить ссылки | ИИ

Запуск (Python 3.9+, данные через стандартный ввод):
  python -I pipeline_view.py --view line -      одна строка для ответа
  python -I pipeline_view.py --view table -     markdown-таблица, видна в любом чате
  python -I pipeline_view.py --view board -     схема: HTML для чата Orca или браузера (--open)
  python -I pipeline_view.py --view board --tickets-dir issues   шаги из файлов задач
  python -I pipeline_view.py --view full --tickets-dir issues    подробно: ещё важность, круги, план времени, что изменилось
  python -I pipeline_view.py --view short --tickets-dir issues   короче: главы, кто делает и проверяет, статус, время

Цвет и шрифт схемы — table_theme.py --for pipeline.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_dashboard  # noqa: E402  (общая палитра и основа вида)
import wide_table  # noqa: E402  (publish: сохранение и строка ::orca-visual)

try:
    import table_theme
except ImportError:
    table_theme = None

MARKS = {"+": "done", ">": "now", "-": "later", "?": "you", "!": "stuck"}
STATES = {"done": ("✓", "Готово"), "now": ("▶", "Сейчас"), "later": ("○", "Потом"),
          "you": ("?", "Ждёт вас"), "stuck": ("!", "Проблема")}
STEP_RE = re.compile(r"([+>?!-])([+>?!-])?\s+(\S.*)")
LIMIT = 200
esc = compare_dashboard.esc

CSS = compare_dashboard.CSS + """.pipe .strip{display:grid;grid-template-columns:4.6em 1fr 5.4em;gap:8px;align-items:center;margin:6px 0}
.pipe .strip span{color:var(--muted);font-size:12px}.pipe .strip span:last-child{text-align:right;font-variant-numeric:tabular-nums}
.pipe .segs{display:flex;gap:3px}
.pipe .segs i{flex:1;height:12px;border-radius:3px;border:1px solid var(--v0);background:none}
.pipe .was .done{background:var(--v0)}.pipe .is .done{background:var(--v1);border-color:var(--v1)}
.pipe .is .now{border-color:var(--v1);background:linear-gradient(90deg,var(--v1) 50%,transparent 50%)}
.pipe .was .now{background:linear-gradient(90deg,var(--v0) 50%,transparent 50%)}
.pipe .segs .you,.pipe .segs .stuck{border-style:dashed}
.pipe ol{list-style:none;margin:12px 0 0;padding:0}
.pipe .step{display:grid;grid-template-columns:2.6em minmax(0,1fr) auto;gap:2px 10px;align-items:baseline;border-top:1px solid var(--border);padding:7px 0}
.pipe .no{color:var(--muted);font-variant-numeric:tabular-nums}
.pipe .step b{font-weight:600}.pipe .who,.pipe .prev{color:var(--muted);font-size:12px}
.pipe .st{font-size:12px;font-weight:600;white-space:nowrap}
.pipe .prev{grid-column:2/-1}
.pipe .st.done{color:var(--good)}.pipe .st.now{color:var(--v1)}.pipe .st.you{color:var(--v2)}.pipe .st.stuck{color:var(--bad)}.pipe .st.later{color:var(--muted)}
.pipe .next{margin:12px 0 0}
"""
# Полосы по умолчанию рассчитаны на заливку; для текста «Сейчас» на тёмном фоне нужен более светлый синий.
PLAIN_CSS = """
.pipe .st.now{color:#7fb0ff}@media (prefers-color-scheme:light){.pipe .st.now{color:var(--v1)}}
"""


def parse(text):
    """Строки «знак название | кто» → {"title", "steps": [{"id", "name", "who", "state", "was"}]}."""
    title, steps = "", []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            title = title or line.lstrip("# ").strip()
            continue
        found = STEP_RE.fullmatch(line)
        if not found:
            raise ValueError(f"строка {number}: нужен знак + > - ? или ! и название шага, а здесь {line[:40]!r}")
        first, second, rest = found.groups()
        name, _, who = (part.strip() for part in rest.partition("|"))
        if not name:
            raise ValueError(f"строка {number}: нет названия шага")
        steps.append({"id": str(len(steps) + 1), "name": name, "who": who, "state": MARKS[second or first],
                      "was": MARKS[first] if second else ""})
    return checked({"title": title or "Ход работы", "steps": steps})


def from_tickets(folder, title=""):
    import render_visual
    states = {"done": "done", "work": "now", "rev": "now", "wait": "later", "new": "later"}
    steps = []
    files = sorted(Path(folder).glob("*.md"), key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.stem)])
    for path in files:
        ticket = render_visual.parse_ticket_markdown(path)
        state = states[ticket["s"]]
        if ticket["ty"] == "HITL" and state == "now":
            state = "you"
        steps.append({"id": ticket["id"], "name": ticket["n"], "who": (ticket["ex"] + ["", ""])[1], "state": state, "was": ""})
    return checked({"title": title or "Ход работы", "steps": steps})


def to_full(data):
    """Подробный вид из простых строк: одна глава. Чего нет в строках, то показано прочерком."""
    codes = {"done": "done", "now": "work", "later": "new", "you": "wait", "stuck": "wait"}
    def row(s):
        out = {"id": s["id"], "n": s["name"], "d": "Проблема" if s["state"] == "stuck" else "", "ty": "HITL" if s["state"] == "you" else "AFK",
               "ex": [s["who"], "", ""] if s["who"] else [], "rv": [], "s": codes[s["state"]]}
        return {**out, "ch": {"s": codes[before(s)]}} if before(s) != s["state"] else out
    return {"title": data["title"], "user_name": "вы", "chapters": [{"l": "1", "n": data["title"], "t": [row(s) for s in data["steps"]]}]}


def checked(data):
    if not data["steps"]:
        raise ValueError("нет ни одного шага")
    if len(data["steps"]) > LIMIT:
        raise ValueError(f"больше {LIMIT} шагов: раздели работу на части")
    return data


def before(step):
    return step["was"] or step["state"]


def facts(data):
    steps = data["steps"]
    return {"all": len(steps), "done": sum(s["state"] == "done" for s in steps), "was": sum(before(s) == "done" for s in steps),
            "moved": any(before(s) != s["state"] for s in steps),
            **{state: [s for s in steps if s["state"] == state] for state in ("now", "you", "stuck", "later")}}


def names(steps):
    return ", ".join(s["name"] for s in steps)


def ahead(data):
    """Что дальше: проблема важнее вопроса, вопрос важнее следующего шага."""
    f = facts(data)
    if f["stuck"]:
        return "решить проблему — " + names(f["stuck"])
    if f["you"]:
        return "ваш ответ — " + names(f["you"])
    if f["now"]:
        return "закончить — " + names(f["now"])
    return names(f["later"][:1]) if f["later"] else "всё готово"


def to_line(data):
    f = facts(data)
    parts = [f"готово {f['done']} из {f['all']}" + (f" (было {f['was']})" if f["moved"] else "")]
    for label, key in (("сейчас", "now"), ("ждёт вас", "you"), ("проблема", "stuck")):
        if f[key]:
            parts.append(f"{label}: {names(f[key])}")
    if f["later"]:
        parts.append(f"потом: {f['later'][0]['name']}" + (f" и ещё {len(f['later']) - 1}" if len(f["later"]) > 1 else ""))
    return f"**{data['title']}:** " + " · ".join(parts)


def to_table(data):
    cell = lambda v: re.sub(r"\s+", " ", v).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;")  # noqa: E731
    who, moved = any(s["who"] for s in data["steps"]), facts(data)["moved"]
    head = ["№", "Шаг"] + (["Кто"] if who else []) + (["Было", "Стало"] if moved else ["Статус"])
    lines = [f"**{data['title']}:** готово {facts(data)['done']} из {facts(data)['all']}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in data["steps"]:
        row = [s["id"], s["name"]] + ([s["who"] or "—"] if who else []) + ([STATES[before(s)][1]] if moved else []) + [STATES[s["state"]][1]]
        lines.append("| " + " | ".join(map(cell, row)) + " |")
    return "\n".join([*lines, "", "Дальше: " + ahead(data)])


def strip(label, css, states):
    done = sum(s == "done" for s in states)
    return (f'<div class="strip {css}"><span>{label}</span><div class="segs" aria-hidden="true">'
            + "".join(f'<i class="{s}"></i>' for s in states) + f"</div><span>{done} из {len(states)}</span></div>")


def render(data):
    steps, moved = data["steps"], facts(data)["moved"]
    strips = (strip("было", "was", [before(s) for s in steps]) if moved else "") + strip("стало" if moved else "готово", "is", [s["state"] for s in steps])
    rows = "".join(
        f'<li class="step"><span class="no">{esc(s["id"])}</span><span><b>{esc(s["name"])}</b>'
        + (f' <span class="who">· {esc(s["who"])}</span>' if s["who"] else "")
        + f'</span><span class="st {s["state"]}">{STATES[s["state"]][0]} {STATES[s["state"]][1]}</span>'
        + (f'<span class="prev">было: {STATES[before(s)][1].lower()}</span>' if before(s) != s["state"] else "") + "</li>" for s in steps)
    look = (table_theme.current_css("pipeline") if table_theme else "") or PLAIN_CSS
    return ('<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<meta name="color-scheme" content="dark light"><title>{esc(data["title"])}</title><style>{CSS}{look}</style></head>'
            f'<body style="margin:0"><div class="cmp pipe"><h2>{esc(data["title"])}</h2>{strips}<ol>{rows}</ol>'
            f'<p class="next"><b>Дальше:</b> {esc(ahead(data))}</p></div></body></html>')


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="файл со строками или «-» (данные из команды)")
    ap.add_argument("--tickets-dir", metavar="ПАПКА", help="взять шаги из файлов задач *.md")
    ap.add_argument("--title", default="", help="название работы")
    ap.add_argument("--view", choices=("line", "table", "short", "board", "full"), default="table")
    ap.add_argument("--open", action="store_true", help="открыть схему в браузере")
    args = ap.parse_args(argv)
    if bool(args.source) == bool(args.tickets_dir):
        raise SystemExit("Ошибка: нужен файл, «-» или --tickets-dir")
    try:
        if args.tickets_dir:
            data = from_tickets(args.tickets_dir, args.title)
        else:
            if args.source == "-" and (sys.stdin is None or sys.stdin.isatty()):
                raise SystemExit("Ошибка: после «-» нужны данные из команды (<<'EOF' … EOF)")
            raw = sys.stdin.buffer.read() if args.source == "-" else Path(args.source).read_bytes()
            data = parse(raw.decode("utf-8-sig"))
            data["title"] = args.title or data["title"]
    except (OSError, ValueError) as e:
        raise SystemExit(f"Ошибка: {e}")
    if args.view in ("short", "board", "full"):
        if args.view != "board":
            import render_visual
            full = render_visual.load_pipeline_data(None, Path(args.tickets_dir), data["title"]) if args.tickets_dir else to_full(data)
            page = render_visual.render_pipeline_html(full, short=args.view == "short")
        else:
            page = render(data)
        if not wide_table.publish(page, data["title"], args.open, prefix="pipeline"):
            print("----- ТЕКСТ ДЛЯ ОТВЕТА -----")
            print(to_table(data))
    else:
        print(to_line(data) if args.view == "line" else to_table(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
