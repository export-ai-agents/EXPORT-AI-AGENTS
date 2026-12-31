"""Progress of work (pipeline): one line, a table, a scheme or a detailed look. Shows what it was and what it is now.

The data is plain lines, one for each step. The sign at the beginning is the state:
  + done   > now   - later   ? waits for the person   ! a problem is in the way
Two signs in a row are before and after: ">+" means "it was now, it is done".
After "|" stands who does it.

  # Site move
  + Make a copy | AI
  >+ Set up the new server | AI
  -> Move the pages | AI
  ? Choose a domain | you
  - Check the links | AI

Start (Python 3.9+, the data through the standard input):
  python -I pipeline_view.py --view line -      one line for the answer
  python -I pipeline_view.py --view table -     a markdown table, any chat shows it
  python -I pipeline_view.py --view board -     a scheme: HTML for the Orca chat or the browser (--open)
  python -I pipeline_view.py --view board --tickets-dir issues   steps from the files of tasks
  python -I pipeline_view.py --view full --tickets-dir issues    in detail: importance, rounds, planned time, what changed
  python -I pipeline_view.py --view short --tickets-dir issues   shorter: chapters, who does and reviews it, status, time

Colour and font of the scheme: table_theme.py --for pipeline.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_dashboard  # noqa: E402  (the common palette and base of the look)
import table_words  # noqa: E402  words in the language of the person
import wide_table  # noqa: E402  (publish: saves the page and prints ::orca-visual)
from table_words import say  # noqa: E402

try:
    import table_theme
except ImportError:
    table_theme = None

MARKS = {"+": "done", ">": "now", "-": "later", "?": "you", "!": "stuck"}
STATES = {"done": ("✓", "Done"), "now": ("▶", "Now"), "later": ("○", "Later"),
          "you": ("?", "Needs you"), "stuck": ("!", "Problem")}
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
# The default bars are made for filling; the text "Now" needs a lighter blue on a dark background.
PLAIN_CSS = """
.pipe .st.now{color:#7fb0ff}@media (prefers-color-scheme:light){.pipe .st.now{color:var(--v1)}}
"""


def parse(text):
    """Lines "sign name | who" → {"title", "lang", "steps": [{"id", "name", "who", "state", "was"}]}."""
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
            raise ValueError(f"line {number}: a sign + > - ? or ! and the name of a step are needed, here is {line[:40]!r}")
        first, second, rest = found.groups()
        name, _, who = (part.strip() for part in rest.partition("|"))
        if not name:
            raise ValueError(f"line {number}: the step has no name")
        steps.append({"id": str(len(steps) + 1), "name": name, "who": who, "state": MARKS[second or first],
                      "was": MARKS[first] if second else ""})
    return checked(title, steps)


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
    return checked(title, steps)


def to_full(data):
    """The detailed look from plain lines: one chapter. What the lines do not tell is shown as a dash."""
    codes = {"done": "done", "now": "work", "later": "new", "you": "wait", "stuck": "wait"}
    def row(s):
        out = {"id": s["id"], "n": s["name"], "d": say(data["lang"], "Problem") if s["state"] == "stuck" else "", "ty": "HITL" if s["state"] == "you" else "AFK",
               "ex": [s["who"], "", ""] if s["who"] else [], "rv": [], "s": codes[s["state"]]}
        return {**out, "ch": {"s": codes[before(s)]}} if before(s) != s["state"] else out
    return {"title": data["title"], "lang": data["lang"], "user_name": say(data["lang"], "you"), "chapters": [{"l": "1", "n": data["title"], "t": [row(s) for s in data["steps"]]}]}


def checked(title, steps):
    if not steps:
        raise ValueError("there is not a single step")
    if len(steps) > LIMIT:
        raise ValueError(f"more than {LIMIT} steps: split the work into parts")
    lang = table_words.language("\n".join([title, *(s["name"] for s in steps)]))
    return {"title": title or say(lang, "Progress of work"), "lang": lang, "steps": steps}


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
    """What is next: a problem comes before a question, a question before the next step."""
    f = facts(data)
    for state, words in (("stuck", "solve the problem: {}"), ("you", "your answer: {}"), ("now", "finish: {}")):
        if f[state]:
            return say(data["lang"], words, names(f[state]))
    return names(f["later"][:1]) if f["later"] else say(data["lang"], "all done")


def to_line(data):
    f, lang = facts(data), data["lang"]
    parts = [say(lang, "{} of {} done (was {})", f["done"], f["all"], f["was"]) if f["moved"] else say(lang, "{} of {} done", f["done"], f["all"])]
    for words, key in (("now: {}", "now"), ("needs you: {}", "you"), ("problem: {}", "stuck")):
        if f[key]:
            parts.append(say(lang, words, names(f[key])))
    if f["later"]:
        first, more = f["later"][0]["name"], len(f["later"]) - 1
        parts.append(say(lang, "later: {}", say(lang, "{} and {} more", first, more) if more else first))
    return f"**{data['title']}:** " + " · ".join(parts)


def to_table(data):
    cell = lambda v: re.sub(r"\s+", " ", v).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;")  # noqa: E731
    f, lang = facts(data), data["lang"]
    who, moved = any(s["who"] for s in data["steps"]), f["moved"]
    head = [say(lang, w) for w in ["№", "Step"] + (["Who"] if who else []) + (["Before", "After"] if moved else ["Status"])]
    lines = [f"**{data['title']}:** " + say(lang, "{} of {} done", f["done"], f["all"]), "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in data["steps"]:
        row = [s["id"], s["name"]] + ([s["who"] or "—"] if who else []) + ([say(lang, STATES[before(s)][1])] if moved else []) + [say(lang, STATES[s["state"]][1])]
        lines.append("| " + " | ".join(map(cell, row)) + " |")
    return "\n".join([*lines, "", say(lang, "Next:") + " " + ahead(data)])


def strip(label, css, states, lang):
    done = sum(s == "done" for s in states)
    return (f'<div class="strip {css}"><span>{esc(say(lang, label))}</span><div class="segs" aria-hidden="true">'
            + "".join(f'<i class="{s}"></i>' for s in states) + f"</div><span>{esc(say(lang, "{} of {}", done, len(states)))}</span></div>")


def render(data):
    steps, moved, lang = data["steps"], facts(data)["moved"], data["lang"]
    strips = (strip("was", "was", [before(s) for s in steps], lang) if moved else "") + strip("after" if moved else "done", "is", [s["state"] for s in steps], lang)
    rows = "".join(
        f'<li class="step"><span class="no">{esc(s["id"])}</span><span><b>{esc(s["name"])}</b>'
        + (f' <span class="who">· {esc(s["who"])}</span>' if s["who"] else "")
        + f'</span><span class="st {s["state"]}">{STATES[s["state"]][0]} {esc(say(lang, STATES[s["state"]][1]))}</span>'
        + (f'<span class="prev">{esc(say(lang, "before: {}", say(lang, STATES[before(s)][1]).lower()))}</span>' if before(s) != s["state"] else "") + "</li>" for s in steps)
    look = (table_theme.current_css("pipeline") if table_theme else "") or PLAIN_CSS
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<meta name="color-scheme" content="dark light"><title>{esc(data["title"])}</title><style>{CSS}{look}</style></head>'
            f'<body style="margin:0"><div class="cmp pipe"><h2>{esc(data["title"])}</h2>{strips}<ol>{rows}</ol>'
            f'<p class="next"><b>{esc(say(lang, "Next:"))}</b> {esc(ahead(data))}</p></div></body></html>')


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="a file with the lines or \"-\" (the data of the command)")
    ap.add_argument("--tickets-dir", metavar="FOLDER", help="take the steps from files of tasks *.md")
    ap.add_argument("--title", default="", help="name of the work")
    ap.add_argument("--view", choices=("line", "table", "short", "board", "full"), default="table")
    ap.add_argument("--open", action="store_true", help="open the scheme in the browser")
    args = ap.parse_args(argv)
    if bool(args.source) == bool(args.tickets_dir):
        raise SystemExit("Error: a file, \"-\" or --tickets-dir is needed")
    try:
        if args.tickets_dir:
            data = from_tickets(args.tickets_dir, args.title)
        else:
            if args.source == "-" and (sys.stdin is None or sys.stdin.isatty()):
                raise SystemExit("Error: \"-\" needs data from the command (<<'EOF' … EOF)")
            raw = sys.stdin.buffer.read() if args.source == "-" else Path(args.source).read_bytes()
            data = parse(raw.decode("utf-8-sig"))
            data["title"] = args.title or data["title"]
    except (OSError, ValueError) as e:
        raise SystemExit(f"Error: {e}")
    if args.view in ("short", "board", "full"):
        if args.view != "board":
            import render_visual
            full = render_visual.load_pipeline_data(None, Path(args.tickets_dir), data["title"]) if args.tickets_dir else to_full(data)
            page = render_visual.render_pipeline_html(full, short=args.view == "short")
        else:
            page = render(data)
        if not wide_table.publish(page, data["title"], args.open, prefix="pipeline"):
            print("----- TEXT FOR THE ANSWER -----")
            print(to_table(data))
    else:
        print(to_line(data) if args.view == "line" else to_table(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
