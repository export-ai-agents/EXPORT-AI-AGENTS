"""The look of comparison tables, dashboards and the pipeline: colour, font, weight, size, density.

The setting is in table_theme.json next to it. wide_table.py, compare_dashboard.py, compare_report.py and pipeline_view.py read it.
No file: the programs keep their plain look. Unknown values are refused.
The settings of the upper level are common. A section wide, compare or pipeline changes the look of its program only.

  python -I table_theme.py                               show the look and all options
  python -I table_theme.py --set accent=green font=serif change only what is named, for all at once
  python -I table_theme.py --for compare --set accent=pink   dashboards only
  python -I table_theme.py --set accent=#4f46e5 font=inter   a colour of your own and a built-in font
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the folder of the script out of the path
import table_words  # noqa: E402  words in the language of the person

FILE = Path(__file__).with_name("table_theme.json")
FONT_FILE = Path(__file__).with_name("table_fonts.json")
HEX = re.compile(r"#[0-9a-f]{6}")

# Accent: light theme, dark theme. A test checks the contrast: ≥ 4.5:1 to the background (WCAG, accessibility rules).
ACCENTS = {
    "blue": ("#1f4fd8", "#6ea8ff"), "green": ("#14693a", "#3ecf7f"), "violet": ("#6b2fd0", "#b794ff"),
    "orange": ("#a33f07", "#ff9f43"), "teal": ("#0b6464", "#2dd4c4"), "pink": ("#ab1c66", "#ff8cc3"),
    "mono": ("#111111", "#f2f2f2"),
}
FONTS = {
    "sans": 'system-ui,-apple-system,"Segoe UI",sans-serif',
    "serif": 'Georgia,Cambria,"Times New Roman",serif',
    "mono": 'ui-monospace,Consolas,Menlo,monospace',
    "wide": 'Verdana,Geneva,"DejaVu Sans",sans-serif',
    "inter": '"Kit Inter",Inter,"Segoe UI",system-ui,sans-serif',
    "manrope": '"Kit Manrope",Manrope,"Segoe UI",system-ui,sans-serif',
    "onest": '"Kit Onest",Onest,"Segoe UI",system-ui,sans-serif',
    "literata": '"Kit Literata",Literata,Georgia,serif',
    "jetbrains": '"Kit JetBrains Mono","JetBrains Mono",ui-monospace,Consolas,monospace',
}
# These fonts are in table_fonts.json and go right into the table: no internet needed. The licence is FONTS_LICENSE.txt.
EMBEDDED = {"inter": "Kit Inter", "manrope": "Kit Manrope", "onest": "Kit Onest", "literata": "Kit Literata", "jetbrains": "Kit JetBrains Mono"}
WEIGHTS = {"light": (400, 500), "normal": (400, 700), "bold": (600, 800)}  # text, headings and main numbers
SIZES = {"s": 12, "m": 14, "l": 16}
DENSITY = {"compact": (4, 9), "normal": (8, 12), "roomy": (13, 16)}
# The third state "now" must not look like the accent.
NOW = {"orange": ("#1f4fd8", "#6ea8ff")}
NOW_DEFAULT = ("#b45309", "#f5a623")

VARS = {
    "accent": {k: {"--tt-accent-l": light, "--tt-accent-d": dark, "--tt-now-l": NOW.get(k, NOW_DEFAULT)[0],
                   "--tt-now-d": NOW.get(k, NOW_DEFAULT)[1]} for k, (light, dark) in ACCENTS.items()},
    "font": {k: {"--tt-font": v} for k, v in FONTS.items()},
    "weight": {k: {"--tt-w": str(a), "--tt-wh": str(b)} for k, (a, b) in WEIGHTS.items()},
    "size": {k: {"--tt-size": f"{v}px", "--tt-zoom": f"{v / 14:.2f}"} for k, v in SIZES.items()},
    "density": {k: {"--tt-py": f"{y}px", "--tt-px": f"{x}px"} for k, (y, x) in DENSITY.items()},
    # Only the comparison table: sign of the score, colours of "Before" and "After", the top left corner, the conclusion on top.
    "score": {k: {"--tt-iw": w, "--tt-ih": h, "--tt-ir": r, "--tt-ic": c, "--tt-ib": b} for k, (w, h, r, c, b) in {
        "bars": ("4px", "10px", "1px", "none", "inline-flex"),
        "stars": ("1.1em", "1.1em", "0", "polygon(50% 2%,62% 36%,98% 37%,70% 59%,80% 94%,50% 73%,20% 94%,30% 59%,2% 37%,38% 36%)", "inline-flex"),
        "dots": ("9px", "9px", "50%", "none", "inline-flex"), "number": ("0", "0", "0", "none", "none")}.items()},
    "pair": {k: {"--tt-was-l": a, "--tt-was-d": b, "--tt-good-l": c, "--tt-good-d": d} for k, (a, b, c, d) in {
        "redgreen": ("#b3261e", "#ff8a8a", "#157a3a", "#4ade80"), "amberblue": ("#8a4b00", "#fbbf24", "#1f4fd8", "#7cb0ff"),
        "accent": ("#5f5f5f", "#a3a3a3", "var(--tt-accent-l)", "var(--tt-accent-d)"), "plain": ("currentColor",) * 4}.items()},
    "corner": {"empty": {"--tt-corner": "none"}, "word": {"--tt-corner": '"Criterion"'}, "arrows": {"--tt-corner": '"↓ criterion, option →"'}},
    "hint": {"on": {"--tt-hint": "block"}, "off": {"--tt-hint": "none"}},
}
WIDE_ONLY = ("score", "pair", "corner", "hint")
KINDS = {"wide": "comparison table", "compare": "dashboard and comparison dashboard", "pipeline": "scheme of the pipeline"}
DEFAULT = {"accent": "blue", "font": "sans", "weight": "normal", "size": "m", "density": "normal",
           "score": "bars", "pair": "redgreen", "corner": "empty", "hint": "on"}

# "Before" and "After" are red and green by default. The mark of a decision is always green: it has a meaning of its own.
WIDE_CSS = """
body{--tt-accent:var(--tt-accent-l);--tt-was:var(--tt-was-l);--tt-good:var(--tt-good-l);--tt-do:#157a3a;font-family:var(--tt-font);font-size:var(--tt-size);font-weight:var(--tt-w)}
@supports (color:light-dark(red,red)){body{--tt-accent:light-dark(var(--tt-accent-l),var(--tt-accent-d));--tt-was:light-dark(var(--tt-was-l),var(--tt-was-d));--tt-good:light-dark(var(--tt-good-l),var(--tt-good-d));--tt-do:light-dark(#157a3a,#4ade80)}}
table{font-size:1em}h3{font-size:1.2em;font-weight:var(--tt-wh)}
th,td{padding:var(--tt-py) var(--tt-px)}
.lab{font-size:.84em;font-weight:var(--tt-wh)}.n{font-size:1.06em;font-weight:var(--tt-wh)}
.meta,.foot,.src,.mono,.pill{font-size:.88em}.now{font-weight:var(--tt-wh)}
.was{color:var(--tt-was)}.now{color:var(--tt-good)}.p-do{color:var(--tt-do)}.off{opacity:.8}.p-no{color:inherit}
thead th{border-bottom:2px solid var(--tt-accent)}thead .lab{border-bottom-color:var(--tt-accent)}
.ans{border-left:4px solid var(--tt-accent)}.ans b,.id,.src{color:var(--tt-accent)}
.ai{color:var(--tt-accent);border-color:var(--tt-accent)}
.bars i.on,.bars.gr i.on{background:var(--tt-accent)}
.bars.gr{display:var(--tt-ib)}.bars.gr i{width:var(--tt-iw);height:var(--tt-ih);border-radius:var(--tt-ir);clip-path:var(--tt-ic)}
thead .lab{vertical-align:bottom}thead .lab::before{content:var(--tt-corner);text-transform:none;letter-spacing:0;font-weight:var(--tt-w);opacity:.75}
.ans{display:var(--tt-hint)}
"""
# The grey of "before" is darker or lighter than the accent: the bars differ without colour too.
COMPARE_CSS = """
.cmp{--v0:#6f6f6f;--v1:var(--tt-accent-d);--v2:var(--tt-now-d);font-family:var(--tt-font);font-size:var(--tt-size);font-weight:var(--tt-w)}
@media (prefers-color-scheme:light){.cmp{--v0:#8c8c8c;--v1:var(--tt-accent-l);--v2:var(--tt-now-l)}}
.cmp h2{font-size:1.3em;font-weight:var(--tt-wh)}.cmp h3{font-size:1.1em;font-weight:var(--tt-wh)}
.cmp .sub,.cmp .card .t,.cmp .delta,.cmp table,.cmp summary{font-size:.94em}
.cmp .big{font-size:1.9em;font-weight:var(--tt-wh)}.cmp .delta,.cmp th{font-weight:var(--tt-wh)}
.cmp .row{font-size:.88em;grid-template-columns:4.6em 1fr 6.6em;margin:calc(var(--tt-py)*.75) 0}
.cmp .legend,.cmp .note,.cmp code{font-size:.88em}
.cmp .card{padding:calc(var(--tt-py) + 8px) calc(var(--tt-px) + 4px)}
.cmp th,.cmp td{padding:calc(var(--tt-py)*.8) 8px}
"""
# Comparison dashboard: cards with bars and a table. The difference stays red and green: these have a meaning of their own.
REPORT_CSS = """
body{--new:var(--tt-accent-l);font-family:var(--tt-font);font-size:var(--tt-size);font-weight:var(--tt-w)}
@media (prefers-color-scheme:dark){body{--new:var(--tt-accent-d)}}
h2{font-size:1.3em;font-weight:var(--tt-wh)}h3{font-size:1.08em;font-weight:var(--tt-wh)}
.grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,17.4em),1fr))}.k,.brow,.note,figure{font-size:.9em}.k b,.val,.good,.bad{font-weight:var(--tt-wh)}table{font-size:.96em}th{font-size:.86em}
.card{padding:calc(var(--tt-py) + 6px) calc(var(--tt-px) + 4px)}.brow{grid-template-columns:minmax(3.3em,auto) 1fr minmax(4em,auto);margin:calc(var(--tt-py)*.8) 0}th,td{padding:var(--tt-py) var(--tt-px)}
"""
# The scheme of the pipeline stands on the same base as the cards. Here are only its own parts.
PIPELINE_CSS = COMPARE_CSS + """
.pipe .step{padding:calc(var(--tt-py)*.9) 0}.pipe .step b{font-weight:var(--tt-wh)}
.pipe .st,.pipe .who,.pipe .prev,.pipe .strip span{font-size:.88em}.pipe .st{font-weight:var(--tt-wh)}
"""

# The detailed pipeline. The sizes in its template are fixed, so "size" changes the scale of the whole page.
FULL_CSS = """
body{--tk-accent:var(--tt-accent-l);font-family:var(--tt-font);font-weight:var(--tt-w);zoom:var(--tt-zoom)}
@media (prefers-color-scheme:dark){body{--tk-accent:var(--tt-accent-d)}}
.n,.bn,.bl,.id,h3{font-weight:var(--tt-wh)}.row{padding-block:var(--tt-py)}.prog b{background:var(--tk-accent)}
"""


def _light(rgb):
    """Brightness of a colour by the WCAG rules: 0 — black, 1 — white."""
    a, b, c = (v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb)
    return 0.2126 * a + 0.7152 * b + 0.0722 * c


def custom_accent(colour):
    """A colour of their own, #rrggbb: darker for the light theme, lighter for the dark one, just enough to read the text (≥ 4.5:1).

    The start page has the same formula. A test compares both results.
    """
    rgb = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]

    def shift(target, fits):
        for k in range(51):
            mixed = [(v * (50 - k) + target * k + 25) // 50 for v in rgb]
            if fits(_light(mixed)):
                break
        return "#" + "".join(f"{v:02x}" for v in mixed)
    red, green, blue = rgb
    orange = red >= green >= blue and red > blue and 60 * (green - blue) >= 12 * (red - blue)
    now = NOW["orange"] if orange else NOW_DEFAULT
    return {"--tt-accent-l": shift(0, lambda x: x <= 0.13), "--tt-accent-d": shift(255, lambda x: x >= 0.31), "--tt-now-l": now[0], "--tt-now-d": now[1]}


def keys(kind):
    """The settings this program has."""
    return [k for k in VARS if kind == "wide" or k not in WIDE_ONLY]


def _flat(look, kind="wide"):
    for key, value in look.items():
        if key not in keys(kind):
            raise ValueError(f"look of tables: no setting {str(key)[:40]!r}")
        own = key == "accent" and isinstance(value, str) and HEX.fullmatch(value)
        if not own and (not isinstance(value, str) or value not in VARS[key]):
            raise ValueError(f"look of tables: {key} — only {', '.join(VARS[key])}" + (" or a colour #rrggbb in small letters" if key == "accent" else ""))
    return look


def check(look):
    """The full look from a setting. An unknown key or value — ValueError."""
    if not isinstance(look, dict):
        raise ValueError("the look of tables must be a set of settings")
    own = {}
    for kind in KINDS:
        if kind in look:
            if not isinstance(look[kind], dict):
                raise ValueError(f"look of tables: the section {kind} must be a set of settings")
            if look[kind]:
                own[kind] = dict(_flat(look[kind], kind))
    return {**DEFAULT, **_flat({k: v for k, v in look.items() if k not in KINDS}), **own}


def for_kind(look, kind):
    """The look of one program: the common settings and its own on top of them."""
    full = check(look)
    return {**{k: full[k] for k in keys(kind)}, **full.get(kind, {})}


def load(path=FILE):
    """The look from the file or None. A damaged file does not break a table: a warning and the plain look."""
    try:
        return check(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"WARNING: table_theme.json was not read ({e}). The plain look is shown.", file=sys.stderr)
        return None


def variables(look, kind="wide"):
    out = {}
    for key, value in for_kind(look, kind).items():
        out.update(VARS[key][value] if value in VARS[key] else custom_accent(value))
    return out


def font_face(font):
    """The CSS rule with the font inside. No file or a damaged one — empty, the table takes a similar font of the system."""
    if font not in EMBEDDED:
        return ""
    try:
        data = "".join(json.loads(FONT_FILE.read_text(encoding="ascii"))[font])
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", data):
        return ""
    return f'@font-face{{font-family:"{EMBEDDED[font]}";font-weight:400 800;font-display:block;src:url(data:font/woff2;base64,{data}) format("woff2")}}'


def css(kind, look, lang="en"):
    """An addition to the CSS of a program: kind — wide, compare, report, pipeline or full. report shares the look of compare, full that of pipeline."""
    selector, rules = {"wide": ("body", WIDE_CSS), "compare": (".cmp", COMPARE_CSS), "report": ("body", REPORT_CSS), "pipeline": (".cmp", PIPELINE_CSS), "full": ("body", FULL_CSS)}[kind]
    kind = {"report": "compare", "full": "pipeline"}.get(kind, kind)
    values = variables(look, kind)
    corner = values.get("--tt-corner", "none")
    if corner != "none":
        values["--tt-corner"] = '"' + table_words.say(lang, corner.strip('"')) + '"'
    return "\n" + font_face(for_kind(look, kind)["font"]) + "\n" + selector + "{" + ";".join(f"{k}:{v}" for k, v in values.items()) + "}" + rules


def current_css(kind, lang="en"):
    look = load()
    return css(kind, look, lang) if look else ""


def changed(look, pairs, kind=None):
    """The new look. Without kind all programs change, so the same setting of a single program goes away."""
    full, pairs = check(look), dict(_flat(pairs))
    if kind:
        return check({**full, kind: {**full.get(kind, {}), **pairs}})
    own = {k: {a: b for a, b in full[k].items() if a not in pairs} for k in KINDS if k in full}
    return check({**full, **pairs, **own})


def to_json(look):
    return json.dumps(check(look), ensure_ascii=False, indent=2) + "\n"


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", nargs="+", metavar="KEY=VALUE", default=[])
    parser.add_argument("--for", dest="kind", choices=tuple(KINDS), help="change the look of one program only")
    args = parser.parse_args(argv)
    look = load() or dict(DEFAULT)
    if args.set:
        try:
            pairs = [item.partition("=") for item in args.set]
            look = changed(look, {k.strip(): v.strip() for k, _, v in pairs}, args.kind)
            pending = FILE.with_suffix(".tmp")
            pending.write_bytes(to_json(look).encode("utf-8"))
            os.replace(pending, FILE)
        except (OSError, ValueError) as e:
            raise SystemExit(f"Error: {e}")
        print("Saved. New tables will have this look.")
    for key in VARS:
        print(f"{key}: {look[key]}  (options: {', '.join(VARS[key])})")
    for kind, title in KINDS.items():
        if kind in look:
            print(f"only {kind} ({title}): " + ", ".join(f"{k}={v}" for k, v in look[kind].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
