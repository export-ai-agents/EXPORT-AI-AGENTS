"""Comparison dashboard (before → after) -> HTML for the Orca chat. The same for every AI.

The look: cards with bars "Before / After", pairs of pictures side by side, a table
"Before / After / Difference", lists, a note. The program works out the difference, percents and colours.
Other looks: a dashboard — compare_dashboard.py, a comparison table — wide_table.py.
Outside Orca it prints a text for the answer too; --text prints the text in Orca as well.

Start (one call; the data is a JSON file or "-" = right from the command):
  Bash:        python -I compare_report.py [--open] [--out copy.html] - <<'EOF'
               { …JSON… }
               EOF
  PowerShell:  $OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); @'
               { …JSON… }
               '@ | python -I compare_report.py -
Put the line ::orca-visual into the answer unchanged. Write paths to pictures with "/".

The JSON (UTF-8). Only "title" and at least one section are required. An unknown key is an error (a guard against typos).
{
  "title": "Title",
  "labels": ["Before", "After"],          # optional: labels of your own, for example ["Sample", "Result"]
  "better": "lower",                      # "lower" less is better (the default), "higher", "none" — no colour
  "sections": [                           # cards with bars; the same numbers go into the table
    {"heading": "Prices", "unit": "€", "scale": "shared",   # shared — one scale for the bars (the default), own — each its own
     "better": "lower",
     "items": [{"name": "Laptop A", "before": 1200, "after": 990,       # no measurement — null: "—" in the cell, no bar
                "unit": "€", "better": "lower", "approx": false}]}],    # approx: true — "≈" before the numbers
  "images": [                             # pairs of pictures side by side (png, jpg, webp, gif)
    {"heading": "Head", "height": 260,
     "items": [{"name": "Front", "before": "folder/a.png", "after": "folder/b.png"}]}],
  "rows": [                               # lines for the table only: numbers or text
    {"name": "Hair", "before": "yes", "after": "no", "delta": "not started", "tone": "bad"}],  # tone: good, bad, neutral
  "table_heading": "All numbers",
  "lists": [{"heading": "What is inside", "items": [{"title": "Switched off: 2", "tone": "bad", "points": ["a", "b"]}]}],
  "note": "where the numbers come from (a line or a list of lines)"
}
"""
import argparse
import base64
import html
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the folder of the script out of the path
import table_words  # noqa: E402  words in the language of the person
import wide_table  # noqa: E402  (publish: saves to ORCA_CHAT_SCRATCH_DIR and prints ::orca-visual)
from table_words import say  # noqa: E402
try:
    import table_theme  # noqa: E402  the look the person chose (table_theme.json)
except ImportError:  # the program was copied without it: the plain look
    table_theme = None

DASH, MINUS = "—", "−"
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
MAX_IMAGE = 5 * 1024 * 1024
MAX_IMAGES = 20 * 1024 * 1024
BETTER = ("lower", "higher", "none")
TONES = ("good", "bad", "neutral")
TEXT = ("title", "heading", "name", "unit", "delta", "table_heading")
LIMIT = 1e15

PALETTE = {
    "light": "--bg:#fff;--fg:#171717;--mut:#5f6673;--track:#eceef1;--card:#fff;--line:#e1e4e8;--old:#7d8492;--new:#2563eb;--good:#15803d;--bad:#dc2626;--img:#d8d8d8",
    "dark": "--bg:#141416;--fg:#f3f4f6;--mut:#a3aab6;--track:#26272b;--card:#1c1d21;--line:#2e3036;--old:#8b8f9a;--new:#60a5fa;--good:#4ade80;--bad:#f87171",
}
CSS = f"""
:root{{{PALETTE["light"]}}}
@media (prefers-color-scheme:dark){{:root{{{PALETTE["dark"]}}}}}
""" + """*{box-sizing:border-box}
body{margin:0;padding:16px;font:13.5px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--fg)}
.wrap{max-width:1040px;margin:0 auto}
h2{margin:0 0 14px;font-size:18px}h3{margin:20px 0 10px;font-size:14.5px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}
.card{min-width:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.k{font-size:12px;color:var(--mut);margin-bottom:4px;overflow-wrap:anywhere}.k b{color:var(--fg)}
.brow{display:grid;grid-template-columns:minmax(48px,auto) 1fr minmax(76px,auto);gap:8px;align-items:center;margin:7px 0;font-size:12px}
.lab{color:var(--mut)}.val{text-align:right;font-weight:700;white-space:nowrap;font-variant-numeric:tabular-nums}
.track{height:12px;background:var(--track);border-radius:4px;overflow:hidden}
.bar{height:100%;min-width:2px;border-radius:4px}.old{background:var(--old)}.new{background:var(--new)}
.good{color:var(--good);font-weight:700}.bad{color:var(--bad);font-weight:700}.neutral{color:var(--mut);font-weight:600}
.pair{display:flex;gap:8px}figure{margin:0;flex:1 1 0;min-width:0;text-align:center;font-size:12px}
figure img{display:block;width:100%;height:var(--h);object-fit:contain;background:var(--img);border-radius:6px;margin-bottom:6px}
.tbl{border:1px solid var(--line);border-radius:10px;background:var(--card);overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:9px 12px;border-bottom:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left}tr:last-child td{border-bottom:none}
th{font-size:11.5px;color:var(--mut)}
ul{margin:6px 0 0;padding-left:18px}li{margin:3px 0;overflow-wrap:anywhere}
.note{margin:14px 0 0;font-size:12px;color:var(--mut)}
@media (max-width:600px){body{padding:10px}th,td{padding:7px 8px;font-size:12px}}
"""


def esc(v):
    return html.escape(str(v), quote=True)


def text(v, where):
    if not isinstance(v, str):
        raise ValueError(f"{where}: a text in quotation marks is needed, not {type(v).__name__}")
    return v


def unique(pairs):
    """A repeated key in the JSON is an error: otherwise the first section would vanish silently."""
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"the key \"{k}\" is repeated")
        out[k] = v
    return out


def check(obj, where, allowed, required=()):
    if not isinstance(obj, dict):
        raise ValueError(f"{where}: an object {{…}} is needed")
    extra = sorted(set(obj) - set(allowed))
    if extra:
        raise ValueError(f"{where}: unknown key {', '.join(extra)}; allowed: {', '.join(allowed)}")
    for key in required:
        if obj.get(key) in (None, ""):
            raise ValueError(f"{where}: \"{key}\" is missing")
    for key in TEXT:
        if key in obj:
            text(obj[key], f"{where}.{key}")
    if not isinstance(obj.get("approx", False), bool):
        raise ValueError(f"{where}.approx: only true or false")


def items_of(obj, where, key="items", required=True):
    got = obj.get(key)
    if got is None and not required:
        return []
    if not isinstance(got, list) or (required and not got):
        raise ValueError(f"{where}: \"{key}\" must be a list that is not empty")
    return got


def choice(value, options, where):
    if value not in options:
        raise ValueError(f"{where}: {value!r}, allowed: {', '.join(options)}")
    return value


def number(v, where):
    """A number or None; a text, true/false and NaN are errors, so that no measurement vanishes silently."""
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) <= LIMIT:  # NaN lands here too
        raise ValueError(f"{where}: a number (up to 10^15) or null is needed, not {str(v)[:40] if not isinstance(v, int) else type(v).__name__}")
    return v


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fmt(v, approx=False, lang="en"):
    if v is None or v == "":
        return DASH
    if not is_number(v):
        return str(v)
    a = abs(v)
    if a >= 1_000_000:
        for size, name in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
            if a >= size:
                break
        body, exact = f"{a / size:.1f}".replace(".", ",") + " " + say(lang, name), (a * 10 / size) == int(a * 10 / size)
        approx = approx or not exact
    else:
        # small numbers keep three significant digits, otherwise 0.004 would become zero; rounded — "≈"
        digits = 2 if a >= 0.1 or a == 0 else min(12, 2 - math.floor(math.log10(a)))
        raw = f"{a:,.{digits}f}"
        approx = approx or not math.isclose(float(raw.replace(",", "")), a, rel_tol=1e-9)
        body = raw.rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    return ("≈" if approx else "") + (MINUS if v < 0 and body != "0" else "") + body


def delta(before, after, better, lang="en"):
    """(text, colour): −45%, +12,5%, ×7,3; from zero and negative numbers — the difference as a number."""
    if before is None or after is None:
        return DASH, "neutral"
    diff = after - before
    if diff == 0:
        return say(lang, "no change"), "neutral"
    sign = "+" if diff > 0 else MINUS
    if before <= 0 or after < 0:
        shown = sign + fmt(abs(diff), lang=lang)
    elif after >= 2 * before:
        shown = f"×{after / before:.1f}"
    else:
        p = abs(diff) / before * 100
        shown = f"{sign}{p:.1f}%" if p >= 0.05 else f"{sign}<0.1%"
        if after > 0 and shown == MINUS + "100.0%":
            shown = MINUS + ">99.9%"
    if better == "none":
        return shown.replace(".", ","), "neutral"
    return shown.replace(".", ","), "good" if (diff < 0) == (better == "lower") else "bad"


def bar_card(item, labels, top, lang):
    rows = ""
    for label, value, css in zip(labels, (item["before"], item["after"]), ("old", "new")):
        bar = ""
        if value is not None and value > 0:
            bar = f'<div class="bar {css}" style="width:{value / top * 100:.1f}%"></div>'
        rows += (f'<div class="brow"><span class="lab">{esc(label)}</span><div class="track">{bar}</div>'
                 f'<span class="val">{esc(fmt(value, item["approx"], lang))}</span></div>')
    unit = f', {esc(item["unit"])}' if item["unit"] else ""
    shown, tone = item["delta"]
    return (f'<div class="card"><div class="k"><b>{esc(item["name"])}</b>{unit}</div>{rows}'
            f'<div class="{tone}">{esc(shown)}</div></div>')


def read_section(sec, n, better, lang):
    """A section of the JSON -> (heading, scale, checked cards)."""
    where = f"sections[{n}]"
    check(sec, where, ("heading", "unit", "scale", "better", "items"))
    better = choice(sec.get("better", better), BETTER, f"{where}.better")
    scale = choice(sec.get("scale", "shared"), ("shared", "own"), f"{where}.scale")
    out = []
    for i, it in enumerate(items_of(sec, where)):
        w = f"{where}.items[{i}]"
        check(it, w, ("name", "before", "after", "unit", "better", "approx"), ("name",))
        if "before" not in it or "after" not in it:
            raise ValueError(f"{w}: \"before\" and \"after\" are needed (no measurement — null)")
        b, a = number(it["before"], w), number(it["after"], w)
        own = choice(it.get("better", better), BETTER, f"{w}.better")
        out.append({"name": it["name"], "before": b, "after": a, "approx": it.get("approx", False),
                    "unit": it.get("unit", sec.get("unit", "")), "delta": delta(b, a, own, lang)})
    return sec.get("heading", ""), scale, out


def section_html(heading, scale, items, labels, lang):
    top = lambda group: max([v for it in group for v in (it["before"], it["after"]) if v is not None and v > 0] or [1])
    cards = "".join(bar_card(it, labels, top(items if scale == "shared" else [it]), lang) for it in items)
    return title_html(heading) + f'<div class="grid">{cards}</div>'


def title_html(heading):
    return f"<h3>{esc(heading)}</h3>" if heading else ""


def image_uri(path, where, budget):
    p = Path(str(path))
    if p.suffix.lower() not in MIME:
        raise ValueError(f"{where}: the picture {p.name} — only {', '.join(MIME)} are allowed")
    if not p.is_file():
        raise ValueError(f"{where}: no picture {p}")
    size = p.stat().st_size
    budget[0] += size
    if size > MAX_IMAGE or budget[0] > MAX_IMAGES:
        raise ValueError(f"{where}: {p.name} is too heavy (up to 5 MB for a picture, 20 MB in all); make the pictures smaller")
    return f"data:{MIME[p.suffix.lower()]};base64,{base64.b64encode(p.read_bytes()).decode()}"


def images_html(sec, n, labels, budget):
    where = f"images[{n}]"
    check(sec, where, ("heading", "height", "items"))
    height = number(sec.get("height", 260), f"{where}.height")
    if height is None or not 40 <= height <= 1200:
        raise ValueError(f"{where}.height: from 40 to 1200")
    cards = ""
    for i, it in enumerate(items_of(sec, where)):
        w = f"{where}.items[{i}]"
        check(it, w, ("name", "before", "after"), ("name", "before", "after"))
        figs = "".join(
            f'<figure><img src="{image_uri(it[k], w, budget)}" alt="{esc(it["name"])}: {esc(lab)}">'
            f'<figcaption>{esc(lab)}</figcaption></figure>' for k, lab in zip(("before", "after"), labels))
        cards += f'<div class="card"><div class="k"><b>{esc(it["name"])}</b></div><div class="pair">{figs}</div></div>'
    return title_html(sec.get("heading", "")) + f'<div class="grid" style="--h:{height:g}px">{cards}</div>'


def table_html(sections, rows, labels, better, heading, lang):
    lines = [(it["name"] + (f', {it["unit"]}' if it["unit"] else ""), fmt(it["before"], it["approx"], lang),
              fmt(it["after"], it["approx"], lang), *it["delta"]) for _, _, items in sections for it in items]
    for i, r in enumerate(rows):
        w = f"rows[{i}]"
        check(r, w, ("name", "before", "after", "delta", "tone", "better"), ("name",))
        b, a = r.get("before"), r.get("after")
        own = choice(r.get("better", better), BETTER, f"{w}.better")
        for v in (b, a):
            if v is not None and not isinstance(v, str):
                number(v, w)
        shown, tone = delta(b, a, own, lang) if is_number(b) and is_number(a) else (DASH, "neutral")
        shown = r.get("delta", shown)
        tone = choice(r.get("tone", tone), TONES, f"{w}.tone")
        lines.append((r["name"], fmt(b, lang=lang), fmt(a, lang=lang), shown, tone))
    if not lines:
        return ""
    body = "".join(f'<tr><td>{esc(n)}</td><td>{esc(b)}</td><td>{esc(a)}</td><td class="{t}">{esc(d)}</td></tr>'
                   for n, b, a, d, t in lines)
    return (title_html(heading) + f'<div class="tbl"><table><thead><tr><th>{esc(say(lang, "Measure"))}</th>'
            f'<th>{esc(labels[0])}</th><th>{esc(labels[1])}</th><th>{esc(say(lang, "Difference"))}</th></tr></thead><tbody>{body}</tbody></table></div>')


def lists_html(sec, n):
    where = f"lists[{n}]"
    check(sec, where, ("heading", "items"))
    cards = ""
    for i, it in enumerate(items_of(sec, where)):
        w = f"{where}.items[{i}]"
        check(it, w, ("title", "tone", "points"), ("title",))
        tone = choice(it.get("tone", "neutral"), TONES, f"{w}.tone")
        points = "".join(f"<li>{esc(text(p, w))}</li>" for p in items_of(it, w, "points"))
        cards += f'<div class="card"><div class="{tone}">{esc(it["title"])}</div><ul>{points}</ul></div>'
    return title_html(sec.get("heading", "")) + f'<div class="grid">{cards}</div>'


def frame(spec):
    """(language, labels, what is better) of the data."""
    lang = spec.get("lang") or table_words.language(table_words.texts(spec))
    return lang, spec.get("labels", [say(lang, "Before (report)"), say(lang, "After (report)")]), spec.get("better", "lower")


def render(spec):
    check(spec, "data", ("title", "lang", "labels", "better", "sections", "images", "rows", "table_heading", "lists", "note"),
          ("title",))
    lang, labels, better = frame(spec)
    if not isinstance(labels, list) or len(labels) != 2 or not all(isinstance(x, str) and x for x in labels):
        raise ValueError("labels: exactly two, for example [\"Before\", \"After\"]")
    better = choice(better, BETTER, "better")
    sections = [read_section(s, n, better, lang) for n, s in enumerate(items_of(spec, "data", "sections", False))]
    budget = [0]
    parts = [images_html(s, n, labels, budget) for n, s in enumerate(items_of(spec, "data", "images", False))]
    parts += [section_html(*s, labels, lang) for s in sections]
    parts.append(table_html(sections, items_of(spec, "data", "rows", False), labels, better,
                            spec.get("table_heading", say(lang, "All numbers")), lang))
    parts += [lists_html(s, n) for n, s in enumerate(items_of(spec, "data", "lists", False))]
    if not any(parts):
        raise ValueError("no data: at least one of sections, images, rows or lists is needed")
    note = spec.get("note") or []
    parts += [f'<p class="note">{esc(text(x, "note"))}</p>' for x in (note if isinstance(note, list) else [note])]
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">'
            f'<title>{esc(spec["title"])}</title><style>{CSS}{table_theme.current_css("report") if table_theme else ""}</style></head><body><div class="wrap">'
            f'<h2>{esc(spec["title"])}</h2>{"".join(parts)}</div></body></html>')


def to_text(spec):
    """The same numbers as a table: for a chat without pictures. Pictures are named in words. render() has checked spec."""
    plain = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    lang, labels, better = frame(spec)
    line = lambda it: (it["name"] + (f', {it["unit"]}' if it["unit"] else ""), fmt(it["before"], it["approx"], lang), fmt(it["after"], it["approx"], lang), it["delta"][0])
    groups = []  # (heading of the section, lines): the sections do not mix
    for n, s in enumerate(spec.get("sections") or []):
        heading, _, items = read_section(s, n, better, lang)
        groups.append((heading, [line(it) for it in items]))
    other = []
    for r in spec.get("rows") or []:
        b, a = r.get("before"), r.get("after")
        shown = delta(b, a, r.get("better", better), lang)[0] if is_number(b) and is_number(a) else DASH
        other.append((r["name"], fmt(b, lang=lang), fmt(a, lang=lang), r.get("delta", shown)))
    if other:
        groups.append((say(lang, "More") if groups else "", other))
    out = [f'### {plain(spec["title"])}']
    for heading, rows in groups:
        out += ["", f"**{plain(heading)}**"] if heading else []
        out += ["", f"| {say(lang, 'Measure')} | {plain(labels[0])} | {plain(labels[1])} | {say(lang, 'Difference')} |", "|---|---|---|---|"]
        out += ["| " + " | ".join(plain(x) for x in row) + " |" for row in rows]
    for s in spec.get("images") or []:
        out += ["", (plain(s["heading"]) if s.get("heading") else say(lang, "Pictures side by side")) + ": " + ", ".join(plain(it["name"]) for it in s["items"]) + "."]
    for s in spec.get("lists") or []:
        out += ["", f'**{plain(s["heading"])}**'] if s.get("heading") else [""]
        out += [f'- {plain(it["title"])}: ' + "; ".join(plain(p) for p in it["points"]) for it in s["items"]]
    note = spec.get("note") or []
    return "\n".join(out + [""] + [plain(x) for x in (note if isinstance(note, list) else [note])]).strip()


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Comparison dashboard for the Orca chat")
    ap.add_argument("source", help="a JSON file or \"-\" (the data of the command)")
    ap.add_argument("--open", action="store_true", help="open in the browser")
    ap.add_argument("--text", action="store_true", help="print the text for the answer too")
    ap.add_argument("--out", metavar="FILE", help="save a copy of the HTML here")
    args = ap.parse_args(argv)
    try:
        if args.source == "-":
            if sys.stdin is None or sys.stdin.isatty():
                raise ValueError("\"-\" needs data from the command (<<'EOF' … EOF)")
            raw = sys.stdin.buffer.read()
        else:
            raw = Path(args.source).read_bytes()
        spec = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        page = render(spec)
        page.encode("utf-8")  # broken letters are an error here, not while the file is written
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(page.encode("utf-8"))  # bytes: Python 3.9 has no newline option for text
            print(f"copy: {out}")
    except (OSError, ValueError, RecursionError) as e:  # ValueError covers JSON errors and the encoding
        raise SystemExit(f"Error: {e}")
    scratch = wide_table.publish(page, str(spec["title"]), args.open, prefix="report")
    if not scratch or args.text:
        print("----- TEXT FOR THE ANSWER -----")
        print(to_text(spec))
    return 0


if __name__ == "__main__":
    sys.exit(main())
