"""Вид таблиц, карточек «было → стало» и схемы pipeline: цвет, шрифт, жирность, размер, плотность.

Настройка лежит рядом в table_theme.json. Её читают wide_table.py, compare_dashboard.py и pipeline_view.py.
Нет файла — у программ прежний вид. Незнакомые значения не принимаются.
Настройки верхнего уровня общие. Раздел wide, compare или pipeline меняет вид только своей программы.

  python -I table_theme.py                               показать вид и все варианты
  python -I table_theme.py --set accent=green font=serif изменить только указанное, сразу у всех
  python -I table_theme.py --for compare --set accent=pink   только карточки «было → стало»
  python -I table_theme.py --set accent=#4f46e5 font=inter   свой цвет и встроенный шрифт
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

FILE = Path(__file__).with_name("table_theme.json")
FONT_FILE = Path(__file__).with_name("table_fonts.json")
HEX = re.compile(r"#[0-9a-f]{6}")

# Акцент: светлая тема, тёмная тема. Контраст проверяет тест: ≥ 4,5:1 к фону (WCAG, правила доступности).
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
# Эти шрифты лежат в table_fonts.json и вставляются прямо в таблицу: интернет не нужен. Лицензия — FONTS_LICENSE.txt.
EMBEDDED = {"inter": "Kit Inter", "manrope": "Kit Manrope", "onest": "Kit Onest", "literata": "Kit Literata", "jetbrains": "Kit JetBrains Mono"}
WEIGHTS = {"light": (400, 500), "normal": (400, 700), "bold": (600, 800)}  # текст, заголовки и главные числа
SIZES = {"s": 12, "m": 14, "l": 16}
DENSITY = {"compact": (4, 9), "normal": (8, 12), "roomy": (13, 16)}
# Третье состояние «сейчас» не должно совпадать с акцентом.
NOW = {"orange": ("#1f4fd8", "#6ea8ff")}
NOW_DEFAULT = ("#b45309", "#f5a623")

VARS = {
    "accent": {k: {"--tt-accent-l": light, "--tt-accent-d": dark, "--tt-now-l": NOW.get(k, NOW_DEFAULT)[0],
                   "--tt-now-d": NOW.get(k, NOW_DEFAULT)[1]} for k, (light, dark) in ACCENTS.items()},
    "font": {k: {"--tt-font": v} for k, v in FONTS.items()},
    "weight": {k: {"--tt-w": str(a), "--tt-wh": str(b)} for k, (a, b) in WEIGHTS.items()},
    "size": {k: {"--tt-size": f"{v}px"} for k, v in SIZES.items()},
    "density": {k: {"--tt-py": f"{y}px", "--tt-px": f"{x}px"} for k, (y, x) in DENSITY.items()},
}
KINDS = {"wide": "варианты рядом", "compare": "было → стало", "pipeline": "схема pipeline"}
DEFAULT = {"accent": "blue", "font": "sans", "weight": "normal", "size": "m", "density": "normal"}

# Цвета «Было» и «Станет» остаются красным и зелёным: у них свой смысл, акцент его не меняет.
WIDE_CSS = """
body{--tt-accent:var(--tt-accent-l);--tt-was:#b3261e;--tt-good:#157a3a;font-family:var(--tt-font);font-size:var(--tt-size);font-weight:var(--tt-w)}
@supports (color:light-dark(red,red)){body{--tt-accent:light-dark(var(--tt-accent-l),var(--tt-accent-d));--tt-was:light-dark(#b3261e,#ff8a8a);--tt-good:light-dark(#157a3a,#4ade80)}}
table{font-size:1em}h3{font-size:1.2em;font-weight:var(--tt-wh)}
th,td{padding:var(--tt-py) var(--tt-px)}
.lab{font-size:.84em;font-weight:var(--tt-wh)}.n{font-size:1.06em;font-weight:var(--tt-wh)}
.meta,.foot,.src,.mono,.pill{font-size:.88em}.now{font-weight:var(--tt-wh)}
.was{color:var(--tt-was)}.now,.p-do{color:var(--tt-good)}.off{opacity:.8}.p-no{color:inherit}
thead th{border-bottom:2px solid var(--tt-accent)}thead .lab{border-bottom-color:var(--tt-accent)}
.ans{border-left:4px solid var(--tt-accent)}.ans b,.id,.src{color:var(--tt-accent)}
.ai{color:var(--tt-accent);border-color:var(--tt-accent)}
.bars i.on,.bars.gr i.on{background:var(--tt-accent)}
"""
# Серый для «было» темнее и светлее акцента: полосы различаются и без цвета.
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
# Схема pipeline стоит на той же основе, что карточки. Здесь — только её собственные части.
PIPELINE_CSS = COMPARE_CSS + """
.pipe .step{padding:calc(var(--tt-py)*.9) 0}.pipe .step b{font-weight:var(--tt-wh)}
.pipe .st,.pipe .who,.pipe .prev,.pipe .strip span{font-size:.88em}.pipe .st{font-weight:var(--tt-wh)}
"""


def _light(rgb):
    """Яркость цвета по правилам доступности WCAG: 0 — чёрный, 1 — белый."""
    a, b, c = (v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb)
    return 0.2126 * a + 0.7152 * b + 0.0722 * c


def custom_accent(colour):
    """Свой цвет #rrggbb: для светлой темы темнее, для тёмной светлее, ровно настолько, чтобы текст читался (≥ 4,5:1).

    Та же формула — на стартовой странице. Тест сравнивает оба результата.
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


def _flat(look):
    for key, value in look.items():
        if key not in VARS:
            raise ValueError(f"вид таблиц: нет настройки {str(key)[:40]!r}")
        own = key == "accent" and isinstance(value, str) and HEX.fullmatch(value)
        if not own and (not isinstance(value, str) or value not in VARS[key]):
            raise ValueError(f"вид таблиц: {key} — только {', '.join(VARS[key])}" + (" или свой цвет #rrggbb строчными буквами" if key == "accent" else ""))
    return look


def check(look):
    """Полный вид из настройки. Незнакомый ключ или значение — ValueError."""
    if not isinstance(look, dict):
        raise ValueError("вид таблиц должен быть набором настроек")
    own = {}
    for kind in KINDS:
        if kind in look:
            if not isinstance(look[kind], dict):
                raise ValueError(f"вид таблиц: раздел {kind} должен быть набором настроек")
            if look[kind]:
                own[kind] = dict(_flat(look[kind]))
    return {**DEFAULT, **_flat({k: v for k, v in look.items() if k not in KINDS}), **own}


def for_kind(look, kind):
    """Вид одной программы: общие настройки и поверх них её собственные."""
    full = check(look)
    return {**{k: full[k] for k in VARS}, **full.get(kind, {})}


def load(path=FILE):
    """Вид из файла или None. Испорченный файл не ломает таблицу: предупреждение и прежний вид."""
    try:
        return check(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"ВНИМАНИЕ: table_theme.json не прочитан ({e}). Показан обычный вид.", file=sys.stderr)
        return None


def variables(look, kind="wide"):
    out = {}
    for key, value in for_kind(look, kind).items():
        out.update(VARS[key][value] if value in VARS[key] else custom_accent(value))
    return out


def font_face(font):
    """Правило CSS со встроенным шрифтом. Нет файла или он испорчен — пусто, таблица возьмёт похожий шрифт Windows."""
    if font not in EMBEDDED:
        return ""
    try:
        data = "".join(json.loads(FONT_FILE.read_text(encoding="ascii"))[font])
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", data):
        return ""
    return f'@font-face{{font-family:"{EMBEDDED[font]}";font-weight:400 800;font-display:block;src:url(data:font/woff2;base64,{data}) format("woff2")}}'


def css(kind, look):
    """Добавка к CSS программы: kind — wide, compare или pipeline."""
    selector, rules = {"wide": ("body", WIDE_CSS), "compare": (".cmp", COMPARE_CSS), "pipeline": (".cmp", PIPELINE_CSS)}[kind]
    return "\n" + font_face(for_kind(look, kind)["font"]) + "\n" + selector + "{" + ";".join(f"{k}:{v}" for k, v in variables(look, kind).items()) + "}" + rules


def current_css(kind):
    look = load()
    return css(kind, look) if look else ""


def changed(look, pairs, kind=None):
    """Новый вид. Без kind меняются все программы, поэтому такая же собственная настройка убирается."""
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
    parser.add_argument("--set", nargs="+", metavar="КЛЮЧ=ЗНАЧЕНИЕ", default=[])
    parser.add_argument("--for", dest="kind", choices=tuple(KINDS), help="изменить вид только одной программы")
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
            raise SystemExit(f"Ошибка: {e}")
        print("Сохранено. Новые таблицы будут в этом виде.")
    for key in VARS:
        print(f"{key}: {look[key]}  (варианты: {', '.join(VARS[key])})")
    for kind, title in KINDS.items():
        if kind in look:
            print(f"только {kind} ({title}): " + ", ".join(f"{k}={v}" for k, v in look[kind].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
