"""Universal adaptive visual renderer for pipeline tables and Before->After audit comparisons.

Supports Orca (::orca-visual), Claude Desktop / Claude.ai HTML Artifact,
ChatGPT Canvas/HTML, standalone offline HTML (light/dark, desktop/mobile),
and plain terminal Markdown. Python 3.9+ stdlib only.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any, Dict, List, Optional


def find_visuals_dir() -> Path:
    root = Path(__file__).resolve().parent.parent
    for candidate in ("visuals", "kit_visuals"):
        path = root / candidate
        if path.is_dir():
            return path
    raise FileNotFoundError(f"Visual templates directory not found under {root}")


def _safe_inline_json(data: Dict[str, Any]) -> str:
    raw = json.dumps(data, ensure_ascii=False, indent=2)
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def inject_json_into_template(template_html: str, script_id: str, data: Dict[str, Any]) -> str:
    pattern = re.compile(
        rf'(<script\s+id="{re.escape(script_id)}"\s+type="application/json">)(.*?)(</script>)',
        re.S,
    )
    safe_json = _safe_inline_json(data)
    replaced, count = pattern.subn(lambda m: f"{m.group(1)}\n{safe_json}\n{m.group(3)}", template_html, count=1)
    if count != 1:
        raise ValueError(f"Template is missing script block #{script_id}")
    return replaced


def is_orca_env(env: Optional[Dict[str, str]] = None) -> bool:
    environ = os.environ if env is None else env
    return bool(environ.get("ORCA_CHAT_SCRATCH_DIR") or environ.get("ORCA_VISUAL_DIR") or environ.get("ORCA_TELEMETRY_DISABLED"))


def _parse_actor(raw: str) -> List[str]:
    if not raw or raw.strip() in ("—", "-"):
        return []
    parts = [p.strip() for p in raw.split("·") if p.strip()]
    if len(parts) >= 3:
        company, model, effort = parts[0], parts[1], parts[2]
        flag = ""
        if any("лимит" in p.lower() or "limit" in p.lower() for p in parts[3:]):
            flag = "limit"
        elif any("независим" in p.lower() or "ind" in p.lower() for p in parts[3:]):
            flag = "ind"
        return [company, model, effort, flag] if flag else [company, model, effort]
    return ["Other", raw.strip(), "medium"]


def parse_ticket_markdown(path: Path) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    title_line = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("#")), path.stem)
    tid = path.stem.split("-", 1)[0]
    name = title_line
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?[a-z]?)\s*[—–-]\s*(.+)$", title_line)
    if m:
        tid, name = m.group(1).strip(), m.group(2).strip()
    meta: Dict[str, str] = {}
    for ln in lines[1:30]:
        if ln.startswith("##"):
            break
        if ":" in ln:
            k, v = ln.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    status_map = {
        "open": "new", "new": "new", "todo": "new",
        "claimed": "work", "in_progress": "work", "in-progress": "work", "in progress": "work", "work": "work",
        "review": "rev", "rev": "rev",
        "blocked": "wait", "wait": "wait", "waiting": "wait",
        "done": "done", "closed": "done", "resolved": "done",
    }
    raw_status = meta.get("status", "new").lower()
    prio_match = re.search(r"(\d)", meta.get("priority", "2"))
    round_match = re.search(r"(\d+)", meta.get("round", "0"))
    return {
        "id": tid,
        "n": name,
        "d": meta.get("summary", ""),
        "ty": "HITL" if meta.get("mode", "AFK").upper() == "HITL" else "AFK",
        "ex": _parse_actor(meta.get("executor", "")),
        "rv": _parse_actor(meta.get("reviewer", "")),
        "s": status_map.get(raw_status, "new"),
        "p": int(prio_match.group(1)) if prio_match else 2,
        "rd": int(round_match.group(1)) if round_match else 0,
        "pl": meta.get("plan", "—"),
        "sp": meta.get("spent", "—"),
        "dep": meta.get("blocked by", "—"),
        "br": meta.get("branch", "—"),
        "cm": meta.get("commit", "—"),
        "chapter": meta.get("chapter", "1"),
    }


def _by_number(name: str) -> List[Any]:
    """2 stands before 10: numbers are compared as numbers."""
    return [int(part) if i % 2 else part for i, part in enumerate(re.split(r"([0-9]+)", name))]


def load_pipeline_data(input_path: Optional[Path], tickets_dir: Optional[Path] = None,
                       title: Optional[str] = None, user_name: Optional[str] = None) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    if input_path and not input_path.is_file():
        raise SystemExit(f"Ошибка: нет файла {input_path}")
    if tickets_dir and not tickets_dir.is_dir():
        raise SystemExit(f"Ошибка: нет папки {tickets_dir}")
    if input_path:
        data = json.loads(input_path.read_text(encoding="utf-8-sig"))
    if tickets_dir:
        chapters_by_id: Dict[str, Dict[str, Any]] = {}
        for ch in data.get("chapters", []):
            cid = str(ch.get("l", "1"))
            chapters_by_id[cid] = {**ch, "t": list(ch.get("t", []))}
        existing_ids = {t.get("id") for ch in chapters_by_id.values() for t in ch["t"]}
        # 101 до 101.1, 9a до 101: по числам, а не по буквам
        for md in sorted(tickets_dir.glob("*.md"), key=lambda p: ([int(n) for n in re.findall(r"\d+", p.stem.split("-", 1)[0])], p.stem)):
            ticket = parse_ticket_markdown(md)
            if ticket["id"] in existing_ids:
                continue
            cid = str(ticket.pop("chapter", "1"))
            if cid not in chapters_by_id:
                chapters_by_id[cid] = {"l": cid, "n": f"Глава {cid}", "gate": "", "open": True, "t": []}
            chapters_by_id[cid]["t"].append(ticket)
        data["chapters"] = [chapters_by_id[k] for k in sorted(chapters_by_id, key=_by_number)]
    if title:
        data["title"] = title
    elif "title" not in data:
        data["title"] = "Пайплайн проекта"
    if user_name:
        data["user_name"] = user_name
    elif "user_name" not in data:
        data["user_name"] = "Пользователь"
    data.setdefault("meta", {"created": "—", "ver": 1, "prev": 0, "upd": "—", "build": "—"})
    data.setdefault("chapters", [])
    data.setdefault("log", [])
    return data


def render_pipeline_html(data: Dict[str, Any], short: bool = False) -> str:
    tpl = (find_visuals_dir() / "pipeline-template.html").read_text(encoding="utf-8-sig")
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))  # под python -I папка скрипта не в пути
        import table_theme  # вид, который выбрал человек (table_theme.json)
        tpl = tpl.replace("</style>", table_theme.current_css("full") + "</style>", 1)
    except ImportError:  # программу скопировали отдельно — обычный вид
        pass
    if short:
        tpl = tpl.replace("<body>", '<body class="short">', 1)
    return inject_json_into_template(tpl, "pipeline-data", data)


def render_pipeline_markdown(data: Dict[str, Any]) -> str:
    status_label = {
        "new": "⚪ Новый",
        "work": "🟡 В работе",
        "rev": "🟣 Проверка",
        "wait": "⏳ Ждёт",
        "done": "🟢 Закрыт",
    }
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [f"# {data.get('title', 'Пайплайн проекта')}", ""]
    lines.append("| № | Глава | Тикет | Тип | Приоритет | Статус | Зависит от |")
    lines.append("|---|---|---|---|---|---|---|")
    for ch in data.get("chapters", []):
        ch_name = f"{ch.get('l', '')}. {ch.get('n', '')}".strip(". ")
        for t in ch.get("t", []):
            st = status_label.get(t.get("s", "new"), t.get("s", "new"))
            lines.append(
                f"| {cell(t.get('id', '—'))} | {cell(ch_name)} | {cell(t.get('n', ''))} | {t.get('ty', 'AFK')} "
                f"| P{t.get('p', 2)} | {st} | {cell(t.get('dep', '—'))} |"
            )
    log = data.get("log", [])
    if log:
        lines += ["", "## Изменения", ""]
        for item in log:
            if len(item) >= 5:
                lines.append(f"- `{item[0]}` · {item[1]}: ~~{item[2]}~~ -> **{item[3]}** — {item[4]}")
    return "\n".join(lines) + "\n"


def render_audit_html(comparison: Dict[str, Any]) -> str:
    tpl = (find_visuals_dir() / "audit-comparison-template.html").read_text(encoding="utf-8-sig")
    return inject_json_into_template(tpl, "audit-data", comparison)


def _ascii_bar(val: int, max_val: int, width: int = 16) -> str:
    if max_val <= 0 or val <= 0:
        return "░" * width
    filled = max(1, min(width, round(val / max_val * width)))
    return "█" * filled + "░" * (width - filled)


def _pct_text(sign: str, pct: float, base: float) -> str:
    """Percent of a zero base is undefined: show "н/д" instead of a misleading 0.0%."""
    return f"{sign}{abs(pct):.1f}%" if base else "н/д"


def _signed(v: float, pct: bool = False) -> str:
    sign = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sign}{abs(v):.1f}" if pct else f"{sign}{abs(int(v))}"


def render_audit_markdown(comparison: Dict[str, Any]) -> str:
    title = comparison.get("title", "Аудит стартового контекста: Было -> Стало")
    totals = comparison.get("totals", {})
    tests = comparison.get("tests", {})
    dom = comparison.get("domain_status", {})
    saved = int(totals.get("saved_tokens", 0))
    saved_pct = float(totals.get("saved_pct", 0.0))
    sign = "-" if saved > 0 else ("+" if saved < 0 else "")

    lines = [
        f"# {title}",
        "",
        f"- **Стартовые токены (новый чат):** {totals.get('startup_tokens_before', 0)} -> "
        f"{totals.get('startup_tokens_after', 0)} ({sign}{abs(saved)} ток., "
        f"{_pct_text(sign, saved_pct, int(totals.get('startup_tokens_before', 0)))})",
        f"- **Тесты:** {tests.get('summary', tests.get('status', 'не запускались'))}",
        f"- **Доменные настройки:** {dom.get('badge', 'Сохранены')} — {dom.get('note', '')}".rstrip(" —"),
        "",
        "## Сравнение показателей",
        "",
        "| Показатель | Было | Стало | Изменение |",
        "|---|---:|---:|---:|",
    ]
    for row in comparison.get("metrics_table", []):
        lines.append(f"| {row['metric']} | {row['before']} | {row['after']} | {row['delta']} |")

    tp = comparison.get("three_point")
    if tp:
        b3, m3, a3 = int(tp.get("baseline", 0)), int(tp.get("phase1", 0)), int(tp.get("phase2", 0))
        max3 = max(1, b3, m3, a3)
        kc, ke = int(tp.get("kit_cost", 0)), int(tp.get("phase2_effect", 0))
        kcp, kep = float(tp.get("kit_cost_pct", 0.0)), float(tp.get("phase2_effect_pct", 0.0))
        lines += [
            "", "## Шкала в 3 точках", "",
            f"- До пакета:      `{_ascii_bar(b3, max3)}` {b3}",
            f"- После этапа 1:  `{_ascii_bar(m3, max3)}` {m3}",
            f"- После этапа 2:  `{_ascii_bar(a3, max3)}` {a3}",
            "",
            f"- **Цена пакета:** {_signed(kc)} ток. ({_signed(kcp, True) + '%' if b3 else 'н/д'})",
            f"- **Эффект этапа 2:** {_signed(ke)} ток. ({_signed(kep, True) + '%' if m3 else 'н/д'})",
        ]

    clients = comparison.get("clients", [])
    if clients:
        max_val = max(1, *(max(c.get("before", 0), c.get("after", 0)) for c in clients))
        lines += ["", "## Шкала по клиентам", ""]
        for c in clients:
            b, a = int(c.get("before", 0)), int(c.get("after", 0))
            sv = int(c.get("saved", b - a))
            sp = float(c.get("saved_pct", 0.0))
            csign = "-" if sv > 0 else ("+" if sv < 0 else "")
            lines.append(f"- **{c['label']}** ({csign}{abs(sv)} ток., {_pct_text(csign, sp, b)})")
            lines.append(f"  - Было:  `{_ascii_bar(b, max_val)}` {b}")
            lines.append(f"  - Стало: `{_ascii_bar(a, max_val)}` {a}")

    p2 = comparison.get("phase2", {})
    if any(p2.get(k) for k in ("kept", "optimized", "declined")):
        lines += ["", "## Фаза 2: итог оптимизации", ""]
        if p2.get("kept"):
            lines.append("- **Оставлено:** " + "; ".join(p2["kept"]))
        if p2.get("optimized"):
            lines.append("- **Оптимизировано:** " + "; ".join(p2["optimized"]))
        if p2.get("declined"):
            lines.append("- **Отклонено:** " + "; ".join(p2["declined"]))

    return "\n".join(lines) + "\n"


def emit_output(html: str, markdown: str, target: str, title: str,
                html_out: Optional[Path] = None, default_filename: str = "visual.html",
                env: Optional[Dict[str, str]] = None) -> str:
    """Write HTML where requested and return stdout payload for the chosen target."""
    environ = os.environ if env is None else env
    # Orca shows only files from ORCA_CHAT_SCRATCH_DIR; ORCA_VISUAL_DIR stays as a manual override.
    orca_dir_str = (environ.get("ORCA_VISUAL_DIR") or environ.get("ORCA_CHAT_SCRATCH_DIR") or "").strip()
    orca_dir = Path(orca_dir_str) if orca_dir_str else None

    def _write_html(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(html.encode("utf-8"))
        return path

    if target == "markdown":
        if html_out:
            _write_html(html_out)
        return markdown

    if target == "artifact":
        if html_out:
            _write_html(html_out)
        return html

    if target == "html":
        if html_out:
            _write_html(html_out)
            return f"Saved HTML visual to {html_out}\n"
        return html

    if target == "orca":
        written: Optional[Path] = None
        if html_out:
            written = _write_html(html_out)
            basename = written.name
            if orca_dir:
                dest = orca_dir / basename
                if dest.resolve() != written.resolve():
                    orca_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(written, dest)
        elif orca_dir:
            written = _write_html(orca_dir / default_filename)
            basename = written.name
        else:
            written = _write_html(Path(default_filename))
            basename = written.name
        safe_title = title.replace('"', "'")
        return f'::orca-visual{{file="{basename}" title="{safe_title}"}}\n'

    # target == "auto"
    parts = [markdown.rstrip("\n")]
    if html_out:
        written = _write_html(html_out)
        if is_orca_env(environ):
            basename = written.name
            if orca_dir:
                dest = orca_dir / basename
                if dest.resolve() != written.resolve():
                    orca_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(written, dest)
            safe_title = title.replace('"', "'")
            parts.append(f'::orca-visual{{file="{basename}" title="{safe_title}"}}')
    return "\n".join(parts) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Universal adaptive visual renderer for pipeline & audit comparison.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_pipe = sub.add_parser("pipeline", help="Render pipeline table")
    p_pipe.add_argument("--input", type=Path, help="Path to pipeline.json")
    p_pipe.add_argument("--tickets-dir", type=Path, help="Optional directory with ticket .md files")
    p_pipe.add_argument("--title", help="Override pipeline title")
    p_pipe.add_argument("--user-name", help="User display name for HITL badges")
    p_pipe.add_argument("--target", choices=("auto", "orca", "artifact", "html", "markdown"), default="auto")
    p_pipe.add_argument("--html-out", type=Path, help="Path to write self-contained HTML")

    p_aud = sub.add_parser("audit", help="Render Before->After audit comparison")
    p_aud.add_argument("--comparison", type=Path, help="Precomputed comparison JSON")
    p_aud.add_argument("--before", type=Path, help="Before snapshot JSON")
    p_aud.add_argument("--after", type=Path, help="After snapshot JSON")
    p_aud.add_argument("--tests-json", type=Path, help="Optional test results JSON")
    p_aud.add_argument("--phase2-json", type=Path, help="Optional Phase 2 summary JSON")
    p_aud.add_argument("--title", help="Override comparison title")
    p_aud.add_argument("--target", choices=("auto", "orca", "artifact", "html", "markdown"), default="auto")
    p_aud.add_argument("--html-out", type=Path, help="Path to write self-contained HTML")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = _build_parser().parse_args(argv)

    if args.command == "pipeline":
        data = load_pipeline_data(args.input, args.tickets_dir, args.title, args.user_name)
        html = render_pipeline_html(data)
        md = render_pipeline_markdown(data)
        out = emit_output(html, md, args.target, data["title"], args.html_out, "pipeline.html")
        sys.stdout.write(out)
        return 0

    if args.command == "audit":
        for given in (args.comparison, args.before, args.after, args.tests_json, args.phase2_json):
            if given and not given.is_file():
                raise SystemExit(f"Ошибка: нет файла {given}")
        if args.comparison:
            comp = json.loads(args.comparison.read_text(encoding="utf-8-sig"))
        elif args.before and args.after:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from context_audit import compute_comparison
            before = json.loads(args.before.read_text(encoding="utf-8-sig"))
            after = json.loads(args.after.read_text(encoding="utf-8-sig"))
            tests = json.loads(args.tests_json.read_text(encoding="utf-8-sig")) if args.tests_json else None
            phase2 = json.loads(args.phase2_json.read_text(encoding="utf-8-sig")) if args.phase2_json else None
            comp = compute_comparison(before, after, tests=tests, phase2=phase2)
        else:
            raise SystemExit("Provide either --comparison or both --before and --after")
        if args.title:
            comp["title"] = args.title
        html = render_audit_html(comp)
        md = render_audit_markdown(comp)
        out = emit_output(html, md, args.target, comp.get("title", "Аудит контекста"), args.html_out, "audit-comparison.html")
        sys.stdout.write(out)
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
