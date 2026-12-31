"""Cards "before → after" (a comparison in numbers) -> HTML for the Orca chat, an artifact or a browser.

The look: cards with bars "before / after", stacks "what it consists of", series (by number of turns and so on),
single savings, a note. The colours are dark and strong: "before" light grey, "after" deep blue, "now" (a third
measured state) amber; the parts of a stack have 5 colours, each with a contrast ≥ 3:1 to the card and to its neighbour (a test checks it).
The dark theme is the default and follows prefers-color-scheme:dark; the light one needs prefers-color-scheme:light.
Tables that are not about numbers are made by wide_table.py. Here is only a detailed comparison in numbers.

Start (one call; the data is a JSON file or "-" = right from the command):
  Bash:        python -I compare_dashboard.py [--open] [--out copy.html] - <<'EOF'
               { …JSON… }
               EOF
  PowerShell:  $OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); @'
               { …JSON… }
               '@ | python -I compare_dashboard.py -
  A file:      python -I compare_dashboard.py data.json
It writes the HTML to ORCA_CHAT_SCRATCH_DIR (or the folder out next to it) and prints the line ::orca-visual: put it into the answer
unchanged (as with wide_table.py: wide_table.publish). --open opens the browser,
--out <file> saves a copy too, --text prints the text in Orca too.
Outside Orca it prints a markdown table for the answer. Colour, font and weight: table_theme.py.

The JSON (UTF-8, a BOM is fine). No value (null or no key): "—" in the cell and no bar.
{
  "title": "Title", "subtitle": "optional: when it was measured",
  "labels": ["before", "after", "now"],    # optional; by default in the language of the data (+"now" if there is a "now" anywhere)
  "better": "lower",                       # "lower" (less is better, the default) or "higher": the colour of the difference
  "cards": {"heading": "…", "scale": "shared|own", "items": [          # or just a list of cards
      {"name": "Claude", "unit": "tok.",
       "before": 8247, "after": 3035, "now": 3326,                      # or "values": [8247, 3035, 3326]
       "big": "optional: a large text of your own instead of the last value",
       "delta": false,                                                 # false — do not show the difference
       "extra": ["a line under the number, `code` and **bold** work"],
       "labels": ["sample", "result"]}]},                              # optional: states of this one card
  "stacks": {"heading": "…", "items": [                                # "what it consists of"
      {"name": "Claude", "unit": "tok.",
       "before": [{"label": "Rules", "value": 2342}, {"label": "Skills", "value": 2748, "c": 2}],
       "after":  [{"label": "Rules", "value": 2450}],                  # "now" is a third row; or "rows": [{"label", "parts"}]
       "table_extra": [{"label": "Hook, every turn", "values": [185, 153]}]}]},   # only in the table under the stack
  "series": [{"heading": "A long chat", "unit": "tok.", "cards": [
      {"name": "15 turns", "big": "−400 320 tok.", "caption": "all three AIs together",
       "groups": [{"name": "Claude", "note": "−78 660 tok.", "before": 126480, "after": 47820}]}]}],
  "oneoffs": {"heading": "Single savings", "items": [ …like cards, every card has a scale of its own… ]},
  "sections": [{"heading": "…", "items": [ …more sections of cards, like cards… ]}],
  "footnote": "how it was counted (a line or a list of lines)"
}
"""

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the folder of the script out of the path
import table_words  # noqa: E402  words in the language of the person
import wide_table  # noqa: E402  (publish: saves to ORCA_CHAT_SCRATCH_DIR and prints ::orca-visual)
from table_words import say  # noqa: E402
try:
    import table_theme
except ImportError:
    table_theme = None

DEFAULT_LABELS = ["was", "after", "now"]
DASH = "—"
MINUS = "−"

# The palette. A test checks the contrast (WCAG: (L1+0.05)/(L2+0.05)).
#   card/bg — background, old/new/now — bars "before / after / now", c — 5 parts of a stack in order:
#   dark and light take turns, so neighbours differ in brightness (≥ 3:1) and in tone.
PALETTE = {
    "dark": {
        "bg": "#141414", "card": "#1f1f1f", "fg": "#f2f2f2", "muted": "#b4b4b4", "border": "#3d3d3d",
        "old": "#d0d0d0", "new": "#2563eb", "now": "#f5a623", "good": "#4ade80", "bad": "#ff8a8a",
        "c": ["#1868d7", "#f1cc83", "#0e7c4e", "#f8c3dd", "#a623e7"],
    },
    "light": {
        "bg": "#ffffff", "card": "#f4f4f4", "fg": "#111111", "muted": "#4a4a4a", "border": "#cfcfcf",
        "old": "#8c8c8c", "new": "#0a3a94", "now": "#b45309", "good": "#157a3a", "bad": "#b3261e",
        "c": ["#0e3c7d", "#b78014", "#08472d", "#ec509e", "#610f8b"],
    },
}


def _vars(p):
    parts = [f"--bg:{p['bg']}", f"--card:{p['card']}", f"--fg:{p['fg']}", f"--muted:{p['muted']}",
             f"--border:{p['border']}", f"--v0:{p['old']}", f"--v1:{p['new']}", f"--v2:{p['now']}",
             f"--good:{p['good']}", f"--bad:{p['bad']}"]
    parts += [f"--c{i}:{c}" for i, c in enumerate(p["c"], 1)]
    return ";".join(parts)


CSS = (
    f".cmp{{{_vars(PALETTE['dark'])};color:var(--fg);background:var(--bg);padding:12px;"
    'font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:14px;line-height:1.45}\n'
    f"@media (prefers-color-scheme:dark){{.cmp{{{_vars(PALETTE['dark'])}}}}}\n"
    f"@media (prefers-color-scheme:light){{.cmp{{{_vars(PALETTE['light'])}}}}}\n"
    """.cmp *{box-sizing:border-box}
.cmp h2{font-size:18px;margin:0 0 4px}
.cmp h3{font-size:15px;margin:22px 0 8px}
.cmp .sub{color:var(--muted);margin:0 0 14px;font-size:13px}
.cmp .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}
.cmp .card{background:var(--card);color:var(--fg);border:1px solid var(--border);border-radius:10px;padding:16px;container-type:inline-size}
.cmp .card .t{font-size:13px;color:var(--muted)}
.cmp .big{font-size:26px;font-weight:650;font-variant-numeric:tabular-nums;margin:4px 0 2px}
.cmp .delta{font-weight:600;font-size:13px}
.cmp .delta.good{color:var(--good)}
.cmp .delta.bad{color:var(--bad)}
.cmp .row{display:grid;grid-template-columns:62px 1fr 86px;gap:8px;align-items:center;margin:6px 0;font-size:12px}
.cmp .row .lab{color:var(--muted)}
.cmp .row .val{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.cmp .big,.cmp .delta,.cmp td{white-space:nowrap}
.cmp .track{height:12px;position:relative}
.cmp .bar{height:12px;border-radius:0 4px 4px 0;min-width:2px}
/* A narrow card: the bar takes the whole width under the label, otherwise the difference is not seen */
@container (max-width:320px){.cmp .card .row{grid-template-columns:1fr auto;gap:3px 8px}.cmp .card .row>:nth-child(2){grid-column:1/-1;grid-row:2}}
.cmp .v0{background:var(--v0)}
.cmp .v1{background:var(--v1)}
.cmp .v2{background:var(--v2)}
.cmp .stack{display:flex;height:16px;gap:2px;background:var(--card)}  /* a gap of 2px in the colour of the card between the parts */
.cmp .stack span{display:block;height:16px;min-width:2px}
.cmp .stack span:last-child{border-radius:0 4px 4px 0}
.cmp .s1{background:var(--c1)}
.cmp .s2{background:var(--c2)}
.cmp .s3{background:var(--c3)}
.cmp .s4{background:var(--c4)}
.cmp .s5{background:var(--c5)}
.cmp .legend{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;margin:6px 0 2px;color:var(--muted)}
.cmp .legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.cmp table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
.cmp th,.cmp td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:right}
.cmp th:first-child,.cmp td:first-child{text-align:left}
.cmp th{font-weight:600;color:var(--muted)}
.cmp .note{font-size:12px;color:var(--muted);margin-top:16px}
.cmp details{margin-top:10px}
.cmp summary{cursor:pointer;font-size:13px}
.cmp code{font-family:ui-monospace,Consolas,monospace;font-size:12px}
"""
)


# --- Small things ---------------------------------------------------------------------

def esc(s):
    return html.escape(str(s), quote=True)


def rich(s):
    """Escapes and understands `code` and **bold** (after the escaping, so foreign HTML cannot get in)."""
    t = esc(s)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)


def num(v):
    """A number or None (None, a text and true/false are not numbers)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v


def fmt(v):
    """12345 -> "12 345", 4.5 -> "4,5", no value -> "—"; a text stays as it is."""
    if v is None or v == "":
        return DASH
    n = num(v)
    if n is None:
        return str(v)
    if isinstance(n, float) and not n.is_integer():
        a = abs(n)  # small numbers keep three significant digits, otherwise 0.004 would become zero
        digits = 2 if a >= 0.1 else min(12, 2 - math.floor(math.log10(a)))
        s = f"{a:,.{digits}f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    else:
        s = f"{abs(int(n)):,}".replace(",", " ")
    return (MINUS if n < 0 else "") + s


def section(x, default_heading=""):
    """A section is a list of items or an object {"heading", "items"/"cards", ...} -> (heading, items, settings)."""
    if isinstance(x, list):
        return default_heading, x, {}
    if isinstance(x, dict):
        items = x.get("items", x.get("cards", []))
        return x.get("heading", default_heading), items if isinstance(items, list) else [], x
    return default_heading, [], {}


def has_key(obj, key):
    if isinstance(obj, dict):
        return key in obj or any(has_key(v, key) for v in obj.values())
    if isinstance(obj, list):
        return any(has_key(v, key) for v in obj)
    return False


def valid_labels(given):
    return isinstance(given, list) and 2 <= len(given) <= 3 and all(isinstance(x, str) and x for x in given)


def labels_of(spec):
    given = spec.get("labels")
    if valid_labels(given):
        return given
    return [say(language_of(spec), label) for label in DEFAULT_LABELS[:3 if has_key(spec, "now") or has_three(spec) else 2]]


def language_of(spec):
    return spec.get("lang") or table_words.language(table_words.texts(spec))


def has_three(obj):
    """Is there a "values" with three values in a card without labels of its own."""
    if isinstance(obj, dict):
        vals = obj.get("values")
        if isinstance(vals, list) and len(vals) > 2 and not valid_labels(obj.get("labels")):
            return True
        return any(has_three(v) for k, v in obj.items() if k != "table_extra")  # its values go by stacks
    return isinstance(obj, list) and any(has_three(v) for v in obj)


def values_of(item, n):
    """The values of a card by state: "values": [...] or before/after/now. A missing one -> None."""
    raw = item.get("values")
    if not isinstance(raw, list):
        raw = [item.get("before"), item.get("after"), item.get("now")]
    elif len(raw) > n:
        raise ValueError(f"\"{item.get('name', '')}\" has {len(raw)} values and {n} labels: add labels, three at most")
    raw = list(raw)[:n]
    return raw + [None] * (n - len(raw))


def pct(d, base):
    return round(abs(d) / abs(base) * 100, 2) if base else None


def delta_text(a, b, unit, better):
    """The difference a -> b: ("−5 212 tok. (−63,2%)", class good/bad/''). No numbers — None."""
    na, nb = num(a), num(b)
    if na is None or nb is None:
        return None
    d = nb - na
    sign = "" if d == 0 else (MINUS if d < 0 else "+")
    p = pct(d, na)
    text = f"{sign}{fmt(abs(d))}{(' ' + unit) if unit else ''}"
    if p is not None and d != 0:
        text += f" ({sign}{fmt(p)}%)"
    if d == 0:
        cls = ""
    else:
        cls = "good" if (d < 0) == (better == "lower") else "bad"
    return text, cls


# --- Blocks ----------------------------------------------------------------------

def bar_rows(labels, vals, scale, unit):
    out = []
    for i, (lab, v) in enumerate(zip(labels, vals)):
        n = num(v)
        title = f"{lab}: {fmt(v)}{(' ' + unit) if unit and n is not None else ''}"
        if n is None or not scale:
            track = '<div class="track"></div>'
        else:
            track = f'<div class="track"><div class="bar v{i}" style="width:{max(0.5, abs(n) / scale * 100):.2f}%"></div></div>'
        out.append(f'<div class="row" title="{esc(title)}"><span class="lab">{esc(lab)}</span>{track}'
                   f'<span class="val">{esc(fmt(v))}</span></div>')
    return "".join(out)


def scale_of(vals_list):
    nums = [abs(num(v)) for vals in vals_list for v in vals if num(v) is not None]
    return max(nums) if nums else 0


def delta_lines(labels, vals, unit, better):
    pairs = [(i, i + 1) for i in range(len(vals) - 1)]
    if len(vals) > 2:
        pairs.append((0, len(vals) - 1))
    out = []
    for i, j in pairs:
        d = delta_text(vals[i], vals[j], unit, better)
        if d:
            prefix = f"{esc(labels[i])} → {esc(labels[j])}: " if len(vals) > 2 else ""
            out.append(f'<div class="delta {d[1]}">{prefix}{esc(d[0])}</div>')
    return "".join(out)


def card(item, labels, scale, better):
    unit = item.get("unit", "")
    if valid_labels(item.get("labels")):  # the card has states of its own (for example "sample" / "result")
        labels = item["labels"]
    vals = values_of(item, len(labels))
    last = next((v for v in reversed(vals) if v is not None), None)
    big = item["big"] if item.get("big") is not None else f"{fmt(last)}{(' ' + unit) if unit and num(last) is not None else ''}"
    delta = "" if item.get("delta") is False else (
        f'<div class="delta">{esc(item["delta"])}</div>' if isinstance(item.get("delta"), str)
        else delta_lines(labels, vals, unit, better))
    extra = "".join(f'<div class="t">{rich(x)}</div>' for x in (item.get("extra") or []))
    return (f'<div class="card"><div class="t">{esc(item.get("name", ""))}</div><div class="big">{esc(big)}</div>'
            f'{delta}{extra}{bar_rows(labels, vals, scale, unit)}</div>')


def cards_html(sec, labels, better):
    heading, items, opts = section(sec)
    items = [i for i in items if isinstance(i, dict)]
    if not items:
        return ""
    lab_of = [i["labels"] if valid_labels(i.get("labels")) else labels for i in items]
    vl = [values_of(i, len(lb)) for i, lb in zip(items, lab_of)]
    shared = scale_of(vl)
    out = [f"<h3>{esc(heading)}</h3>" if heading else "", '<div class="grid">']
    for item, vals in zip(items, vl):
        scale = scale_of([vals]) if opts.get("scale") == "own" else shared
        out.append(card(item, labels, scale, better))
    out.append("</div>")
    return "".join(out)


def stack_rows(item, labels):
    """[(label, [parts])] from "rows" or from before/after/now."""
    if isinstance(item.get("rows"), list):
        return [(str(r.get("label", "")), [p for p in r.get("parts", []) if isinstance(p, dict)])
                for r in item["rows"] if isinstance(r, dict)]
    rows = []
    for key, lab in zip(("before", "after", "now"), labels):
        if isinstance(item.get(key), list):
            rows.append((lab, [p for p in item[key] if isinstance(p, dict)]))
    return rows


def stack_card(item, labels, lang="en"):
    unit = item.get("unit", "")
    rows = stack_rows(item, labels)
    order = []  # labels of the parts as they first appear -> number of the colour
    for _, parts in rows:
        for p in parts:
            if p.get("label") not in order:
                order.append(p.get("label"))
    colour = {}
    for p in (p for _, parts in rows for p in parts):
        k = p.get("label")
        c = p.get("c")
        colour.setdefault(k, c if isinstance(c, int) and 1 <= c <= 5 else (order.index(k) % 5) + 1)
    totals = [sum(num(p.get("value")) or 0 for p in parts) for _, parts in rows]
    scale = max(totals) if totals else 0
    legend = "".join(f'<span><i class="s{colour[k]}"></i>{esc(k)}</span>' for k in order)
    out = [f'<div class="card"><div class="t">{esc(item.get("name", ""))}</div><div class="legend">{legend}</div>']
    for (lab, parts), total in zip(rows, totals):
        spans = "".join(
            f'<span class="s{colour[p.get("label")]}" style="width:{abs(num(p.get("value"))) / scale * 100:.2f}%" '
            f'title="{esc(p.get("label"))}: {esc(fmt(p.get("value")))}{esc(" " + str(unit)) if unit else ""}"></span>'
            for p in parts if num(p.get("value")) and scale)
        out.append(f'<div class="row"><span class="lab">{esc(lab)}</span><div class="stack">{spans}</div>'
                   f'<span class="val">{esc(fmt(total))}</span></div>')
    head = "".join(f"<th>{esc(lab)}</th>" for lab, _ in rows)
    body = []
    for k in order:
        cells = []
        for _, parts in rows:
            hit = next((p for p in parts if p.get("label") == k), None)
            cells.append(f"<td>{esc(fmt(hit.get('value') if hit else None))}</td>")
        body.append(f"<tr><td>{esc(k)}</td>{''.join(cells)}</tr>")
    for ex in item.get("table_extra") or []:
        if isinstance(ex, dict):
            vals = list(ex.get("values") or [])[:len(rows)]
            vals += [None] * (len(rows) - len(vals))
            body.append(f"<tr><td>{esc(ex.get('label', ''))}</td>{''.join(f'<td>{esc(fmt(v))}</td>' for v in vals)}</tr>")
    out.append(f"<details><summary>{esc(say(lang, "Table"))}</summary><table><tr><th>{esc(say(lang, "Part"))}</th>{head}</tr>{''.join(body)}</table></details></div>")
    return "".join(out)


def stacks_html(sec, labels, lang="en"):
    heading, items, _ = section(sec)
    items = [i for i in items if isinstance(i, dict)]
    if not items:
        return ""
    return (f"<h3>{esc(heading)}</h3>" if heading else "") + '<div class="grid">' + \
        "".join(stack_card(i, labels, lang) for i in items) + "</div>"


def series_html(sec, labels, better):
    out = []
    for block in sec if isinstance(sec, list) else [sec]:
        if not isinstance(block, dict):
            continue
        unit = block.get("unit", "")
        cards = [c for c in block.get("cards", []) if isinstance(c, dict)]
        if not cards:
            continue
        out.append(f"<h3>{esc(block.get('heading', ''))}</h3>" if block.get("heading") else "")
        out.append('<div class="grid">')
        for c in cards:
            groups = [g for g in c.get("groups", []) if isinstance(g, dict)]
            vl = [values_of(g, len(labels)) for g in groups]
            scale = scale_of(vl)
            body = "".join(
                (f'<div class="t" style="margin-top:8px">{esc(g.get("name", ""))}'
                 + (f" — {esc(g['note'])}" if g.get("note") else "") + "</div>")
                + bar_rows(labels, vals, scale, g.get("unit", unit))
                for g, vals in zip(groups, vl))
            out.append(f'<div class="card"><div class="t">{esc(c.get("name", ""))}</div>'
                       + (f'<div class="big">{esc(c["big"])}</div>' if c.get("big") else "")
                       + (f'<div class="t">{esc(c["caption"])}</div>' if c.get("caption") else "")
                       + body + "</div>")
        out.append("</div>")
    return "".join(out)


def render(spec):
    if not isinstance(spec, dict) or not str(spec.get("title", "")).strip():
        raise ValueError("a JSON object with the field title is needed")
    labels, lang = labels_of(spec), language_of(spec)
    better = "higher" if spec.get("better") == "higher" else "lower"
    parts = [
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="dark light"><title>{esc(spec["title"])}</title><style>{CSS}{table_theme.current_css("compare") if table_theme else ""}</style></head>'
        '<body style="margin:0"><div class="cmp">',
        f"<h2>{esc(spec['title'])}</h2>",
    ]
    if spec.get("subtitle"):
        parts.append(f'<p class="sub">{esc(spec["subtitle"])}</p>')
    if spec.get("cards"):
        parts.append(cards_html(spec["cards"], labels, better))
    if spec.get("stacks"):
        parts.append(stacks_html(spec["stacks"], labels, lang))
    if spec.get("series"):
        parts.append(series_html(spec["series"], labels, better))
    if spec.get("oneoffs"):
        sec = spec["oneoffs"]
        if isinstance(sec, list):
            sec = {"items": sec}
        parts.append(cards_html({**sec, "scale": "own"}, labels, better))
    for extra in spec.get("sections") or []:  # any more sections of cards (a heading and states of their own)
        if isinstance(extra, dict):
            parts.append(cards_html(extra, labels, better))
    foot = spec.get("footnote")
    if foot:
        lines = foot if isinstance(foot, list) else [foot]
        parts.append(f'<p class="note">{"<br>".join(rich(x) for x in lines)}</p>')
    parts.append("</div></body></html>")
    return "".join(parts)


def to_text(spec):
    """The same numbers as markdown tables: for a chat without pictures."""
    labels, lang = labels_of(spec), language_of(spec)
    better = "higher" if spec.get("better") == "higher" else "lower"
    plain = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    out = [f"### {plain(spec['title'])}"]
    if spec.get("subtitle"):
        out.append(plain(spec["subtitle"]))

    def table(heading, rows):
        """rows: (name, unit, states, values, its own difference or None). States of its own make a separate table."""
        for names in dict.fromkeys(tuple(r[2]) for r in rows):
            out.extend(["", f"**{plain(heading)}**", ""] if heading else [""])
            out.append(f"| {say(lang, 'Measure')} | " + " | ".join(plain(n) for n in names) + f" | {say(lang, 'Difference')} |")
            out.append("|---" * (len(names) + 2) + "|")
            for name, unit, _, vals, own in (r for r in rows if tuple(r[2]) == names):
                known = [v for v in vals if num(v) is not None]
                d = delta_text(known[0], known[-1], unit, better) if len(known) > 1 else None
                out.append(f"| {plain(name)}{', ' + plain(unit) if unit else ''} | "
                           + " | ".join(plain(fmt(v)) for v in vals) + f" | {plain(own) if own else plain(d[0]) if d else DASH} |")

    def note(name, texts):
        texts = [plain(x) for x in texts if x not in (None, "")]
        if texts:
            out.append(("" if out[-1].startswith("- ") else "\n") + f"- {plain(name)}: " + "; ".join(texts))

    def cards(sec):
        heading, items, _ = section(sec)
        rows = []
        for item in (i for i in items if isinstance(i, dict)):
            names = item["labels"] if valid_labels(item.get("labels")) else labels
            own = item.get("delta")
            rows.append((item.get("name", ""), item.get("unit", ""), names, values_of(item, len(names)),
                         own if isinstance(own, str) else DASH if own is False else None))
        if rows:
            table(heading, rows)
            for item in (i for i in items if isinstance(i, dict)):
                note(item.get("name", ""), [item.get("big"), *(item.get("extra") or [])])

    cards(spec.get("cards"))
    for item in (i for i in section(spec.get("stacks"))[1] if isinstance(i, dict)):
        parts = stack_rows(item, labels)
        order = list(dict.fromkeys(p.get("label") for _, ps in parts for p in ps))
        if order:
            names, unit = [lab for lab, _ in parts], item.get("unit", "")
            rows = [(k, unit, names, [next((p.get("value") for p in ps if p.get("label") == k), None) for _, ps in parts], None)
                    for k in order]
            for ex in (e for e in item.get("table_extra") or [] if isinstance(e, dict)):
                vals = list(ex.get("values") or [])[:len(names)]
                rows.append((ex.get("label", ""), unit, names, vals + [None] * (len(names) - len(vals)), None))
            table(item.get("name", ""), rows)
    series = spec.get("series") or []
    for block in (b for b in (series if isinstance(series, list) else [series]) if isinstance(b, dict)):
        for c in (c for c in block.get("cards", []) if isinstance(c, dict)):
            rows = [(g.get("name", ""), g.get("unit", block.get("unit", "")), labels, values_of(g, len(labels)), None)
                    for g in c.get("groups", []) if isinstance(g, dict)]
            title = " · ".join(str(x) for x in (block.get("heading"), c.get("name")) if x)
            if rows:
                table(title, rows)
            note(c.get("name") or title, [c.get("big"), c.get("caption")])
            for g in (g for g in c.get("groups", []) if isinstance(g, dict)):
                note(g.get("name", ""), [g.get("note")])
    cards(spec.get("oneoffs"))
    for extra in spec.get("sections") or []:
        cards(extra)
    foot = spec.get("footnote")
    if foot:
        out.extend(["", *(plain(x) for x in (foot if isinstance(foot, list) else [foot]))])
    return "\n".join(out).strip()


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Dashboard \"before → after\" for the Orca chat")
    ap.add_argument("source", help="a JSON file or \"-\" (the data of the command)")
    ap.add_argument("--open", action="store_true", help="open in the browser")
    ap.add_argument("--text", action="store_true", help="print the text for the answer too")
    ap.add_argument("--out", metavar="FILE", help="save a copy of the HTML here")
    args = ap.parse_args(argv)
    try:
        if args.source == "-":
            if sys.stdin is None or sys.stdin.isatty():
                raise SystemExit("Error: \"-\" needs data from the command (<<'EOF' … EOF)")
            raw = sys.stdin.buffer.read()
        else:
            raw = Path(args.source).read_bytes()
        spec = json.loads(raw.decode("utf-8-sig"))
        page = render(spec)
    except FileNotFoundError:
        raise SystemExit(f"Error: no file {args.source}")
    except (OSError, UnicodeDecodeError, ValueError) as e:  # ValueError covers json.JSONDecodeError
        raise SystemExit(f"Error: {e}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(page.encode("utf-8"))  # bytes: Python 3.9 has no newline option for text
        print(f"copy: {out}")
    scratch = wide_table.publish(page, str(spec["title"]), args.open, prefix="compare")
    if not scratch or args.text:
        print("----- TEXT FOR THE ANSWER -----")
        print(to_text(spec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
