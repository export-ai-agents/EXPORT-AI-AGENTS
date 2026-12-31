"""Portable, read-only startup-token and existing-setup auditor for AI clients.

Scans Claude, Codex, Gemini/Antigravity, and Cursor configurations without ever
reading or outputting secret values, environment variables, or raw private bodies.
Python 3.9+ stdlib only.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the folder of the script out of the path
import table_words  # noqa: E402  words in the language of the person
from table_words import say  # noqa: E402

CONTEXT_WINDOW = 200_000
MCP_TOKENS_PER_SERVER = 350
LARGE_RULE_LINE_THRESHOLD = 60

CORE_SKILL_NAMES = frozenset({
    "code-review", "code-reviewer", "git", "git-workflow", "testing", "tdd",
    "debugging", "planning", "planner", "docs", "rules", "lessons", "onboarding",
    "audit", "context-audit", "security", "security-review", "refactor", "lint",
    "format", "search", "help", "handoff", "pipeline", "review-two-axes",
})

CLIENT_LABELS = {
    "claude": "Claude",
    "codex": "Codex",
    "gemini": "Gemini / Antigravity",
    "cursor": "Cursor",
}


def est_tokens(text: str) -> int:
    """Estimate token count: Cyrillic ~2.2 chars/token, Latin/other ~4.0 chars/token."""
    if not text:
        return 0
    cyr = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    other = len(text) - cyr
    return max(1, round(cyr / 2.2 + other / 4.0))


def _read_json_safe(path: Path) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _file_metrics(path: Path, rel_path: str, label: str) -> Dict[str, Any]:
    if not path.is_file():
        return {
            "label": label,
            "rel_path": rel_path,
            "exists": False,
            "bytes": 0,
            "lines": 0,
            "tokens": 0,
        }
    try:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
        size = path.stat().st_size
    except OSError:
        return {
            "label": label,
            "rel_path": rel_path,
            "exists": False,
            "bytes": 0,
            "lines": 0,
            "tokens": 0,
        }
    return {
        "label": label,
        "rel_path": rel_path,
        "exists": True,
        "bytes": size,
        "lines": len(raw.splitlines()),
        "tokens": est_tokens(raw),
    }


def parse_skill_md(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    fm = ""
    manual_only = False
    m = re.match(r"^---\r?\n(.*?)\r?\n---", raw, re.S)
    if m:
        fm = m.group(1)
        if re.search(r"(?m)^\s*disable-model-invocation\s*:\s*true\s*$", fm):
            manual_only = True
    return {
        "bytes": path.stat().st_size,
        "lines": len(raw.splitlines()),
        "body_tokens": est_tokens(raw),
        "fm_bytes": len(fm.encode("utf-8")),
        "fm_tokens": est_tokens(fm) if fm else min(est_tokens(raw), 60),
        "manual_only": manual_only,
    }


def _looks_domain_specific(skill_name: str) -> bool:
    norm = skill_name.strip().lower().replace("_", "-")
    return norm not in CORE_SKILL_NAMES


def scan_skills_dir(base: Optional[Path]) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    if base is not None and base.is_dir():
        for entry in sorted(base.iterdir(), key=lambda p: p.name.lower()):
            if not entry.is_dir():
                continue
            sm = entry / "SKILL.md"
            if not sm.is_file():
                continue
            try:
                info = parse_skill_md(sm)
            except OSError:
                continue
            items.append({
                "name": entry.name,
                "looks_domain_specific": _looks_domain_specific(entry.name),
                **info,
            })
    auto_items = [x for x in items if not x["manual_only"]]
    manual_items = [x for x in items if x["manual_only"]]
    return {
        "total_skills": len(items),
        "auto_skills": len(auto_items),
        "manual_skills": len(manual_items),
        "auto_fm_tokens": sum(x["fm_tokens"] for x in auto_items),
        "all_fm_tokens": sum(x["fm_tokens"] for x in items),
        "items": items,
    }


def _count_hooks_obj(hooks_obj: Any) -> int:
    """Count configured hook entries without inspecting or storing commands/env."""
    if isinstance(hooks_obj, list):
        return len(hooks_obj)
    if not isinstance(hooks_obj, dict):
        return 0
    total = 0
    for val in hooks_obj.values():
        if isinstance(val, list):
            for entry in val:
                if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
                    total += len(entry["hooks"])
                else:
                    total += 1
        elif isinstance(val, dict):
            total += len(val)
        elif val:
            total += 1
    return total


def _extract_mcp_server_names(cfg: Optional[Dict[str, Any]]) -> List[str]:
    """Return ONLY MCP server names (dict keys). Never reads env/args/headers/values."""
    if not isinstance(cfg, dict):
        return []
    servers = cfg.get("mcpServers")
    if isinstance(servers, dict):
        return sorted(str(name) for name in servers.keys())
    return []


TOML_NAME = r'''("[^"\n]+"|'[^'\n]+'|[A-Za-z0-9_-]+)'''


def _inline_names(text: str) -> List[str]:
    """Names on the first level of a TOML table written in one line; `text` starts after its opening bracket."""
    depth, fresh, names = 0, True, []
    for part in re.findall(r'''"(?:\\.|[^"\\])*"|'[^']*'|[A-Za-z0-9_-]+|[{}\[\],#]''', text):
        if part in "{[":
            depth += 1
        elif part in "}]":
            depth -= 1
            if depth < 0:
                break
        elif part == ",":
            fresh = depth == 0
        elif fresh and depth == 0:
            names.append(part.strip("\"'"))
            fresh = False
    return names


def _codex_mcp_names(path: Path) -> List[str]:
    """Names of the MCP servers of Codex: headings [mcp_servers.x] of config.toml. Values are never read (Python 3.9 has no tomllib)."""
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return []
    names, inside, top = set(), False, True
    for line in lines:
        if top and re.match(r"\s*mcp_servers\s*=\s*\{", line):
            names.update(_inline_names(line.split("{", 1)[1]))
            continue
        if re.match(r"\s*\[", line):
            found = re.match(r"\s*\[\s*mcp_servers\s*\.\s*" + TOML_NAME, line)
            inside, top = bool(re.match(r"\s*\[\s*mcp_servers\s*\]", line)), False
        else:
            found = re.match(r"\s*" + TOML_NAME + r"\s*[.=]", line) if inside else re.match(r"\s*mcp_servers\s*\.\s*" + TOML_NAME, line) if top else None
        if found:
            names.add(found.group(1).strip("\"'"))
    return sorted(names)


def _count_glob_files(folder: Path, pattern: str) -> int:
    if not folder.is_dir():
        return 0
    return sum(1 for p in folder.glob(pattern) if p.is_file())


def scan_all(home: Optional[Path] = None, workspace: Optional[Path] = None, label: str = "snapshot", selected=None) -> Dict[str, Any]:
    home_dir = Path(home).resolve() if home is not None else Path.home().resolve()
    ws_dir = Path(workspace).resolve() if workspace is not None else None

    claude_dir = home_dir / ".claude"
    codex_dir = home_dir / ".codex"
    gemini_dir = home_dir / ".gemini"
    agents_skills_dir = home_dir / ".agents" / "skills"

    # Shared ~/.agents/skills (used by Codex and Gemini)
    enabled = set(CLIENT_LABELS if selected is None else selected)
    shared_skills = scan_skills_dir(agents_skills_dir if enabled & {"codex", "gemini"} else None)

    # --- Claude ---
    claude_rules = [_file_metrics(claude_dir / "CLAUDE.md", "~/.claude/CLAUDE.md", "Claude global rules")] if "claude" in enabled else []
    if "claude" in enabled and ws_dir is not None:
        claude_rules.append(_file_metrics(ws_dir / "CLAUDE.md", "<workspace>/CLAUDE.md", "Claude workspace rules"))
    claude_skills = scan_skills_dir(claude_dir / "skills" if "claude" in enabled else None)
    claude_agents_count = _count_glob_files(claude_dir / "agents", "*.md") if "claude" in enabled else 0
    claude_settings = _read_json_safe(claude_dir / "settings.json") if "claude" in enabled else None
    claude_plugins_count = 0
    claude_hooks_count = 0
    if claude_settings:
        ep = claude_settings.get("enabledPlugins")
        if isinstance(ep, dict):
            claude_plugins_count = sum(1 for v in ep.values() if bool(v))
        claude_hooks_count = _count_hooks_obj(claude_settings.get("hooks"))
    claude_mcp_names_set = set(_extract_mcp_server_names(claude_settings))
    for extra_mcp in (home_dir / ".claude.json", claude_dir / "mcp.json") if "claude" in enabled else ():
        claude_mcp_names_set.update(_extract_mcp_server_names(_read_json_safe(extra_mcp)))
    if "claude" in enabled and ws_dir is not None:
        claude_mcp_names_set.update(_extract_mcp_server_names(_read_json_safe(ws_dir / ".mcp.json")))
    claude_mcp_names = sorted(claude_mcp_names_set)
    claude_rules_lines = sum(r["lines"] for r in claude_rules)
    claude_rules_tokens = sum(r["tokens"] for r in claude_rules)
    claude_mcp_tokens = len(claude_mcp_names) * MCP_TOKENS_PER_SERVER
    claude_startup = claude_rules_tokens + claude_skills["auto_fm_tokens"] + claude_mcp_tokens
    claude_detected = any(r["exists"] for r in claude_rules) or claude_skills["total_skills"] > 0 or claude_agents_count > 0 or claude_settings is not None or bool(claude_mcp_names)

    # --- Codex ---
    codex_rules = [_file_metrics(codex_dir / "AGENTS.md", "~/.codex/AGENTS.md", "Codex global rules")] if "codex" in enabled else []
    if "codex" in enabled and ws_dir is not None:
        codex_rules.append(_file_metrics(ws_dir / "AGENTS.md", "<workspace>/AGENTS.md", "Codex workspace rules"))
    codex_agents_count = _count_glob_files(codex_dir / "agents", "*.toml") if "codex" in enabled else 0
    codex_hooks_cfg = _read_json_safe(codex_dir / "hooks.json") if "codex" in enabled else None
    codex_hooks_count = _count_hooks_obj(codex_hooks_cfg.get("hooks", codex_hooks_cfg) if codex_hooks_cfg else None)
    codex_rules_lines = sum(r["lines"] for r in codex_rules)
    codex_rules_tokens = sum(r["tokens"] for r in codex_rules)
    codex_mcp_names = _codex_mcp_names(codex_dir / "config.toml") if "codex" in enabled else []
    codex_mcp_tokens = len(codex_mcp_names) * MCP_TOKENS_PER_SERVER
    codex_startup = codex_rules_tokens + shared_skills["auto_fm_tokens"] + codex_mcp_tokens
    codex_detected = any(r["exists"] for r in codex_rules) or codex_agents_count > 0 or codex_hooks_cfg is not None or (codex_dir.is_dir() and "codex" in enabled)

    # --- Gemini / Antigravity ---
    gemini_rules = [_file_metrics(gemini_dir / "GEMINI.md", "~/.gemini/GEMINI.md", "Gemini global rules")] if "gemini" in enabled else []
    if "gemini" in enabled and ws_dir is not None:
        gemini_rules.append(_file_metrics(ws_dir / "AGENTS.md", "<workspace>/AGENTS.md", "Gemini workspace rules"))
    gemini_own_skills = scan_skills_dir(gemini_dir / "skills" if "gemini" in enabled else None)
    gemini_agents_count = _count_glob_files(gemini_dir / "config" / "agents", "*.md") if "gemini" in enabled else 0
    gemini_hooks_cfg = _read_json_safe(gemini_dir / "config" / "hooks.json") if "gemini" in enabled else None
    gemini_hooks_count = _count_hooks_obj(gemini_hooks_cfg.get("hooks", gemini_hooks_cfg) if gemini_hooks_cfg else None)
    gemini_mcp_names = _extract_mcp_server_names(_read_json_safe(gemini_dir / "config" / "mcp_config.json")) if "gemini" in enabled else []
    gemini_rules_lines = sum(r["lines"] for r in gemini_rules)
    gemini_rules_tokens = sum(r["tokens"] for r in gemini_rules)
    gemini_auto_skills_count = gemini_own_skills["auto_skills"] + shared_skills["auto_skills"]
    gemini_manual_skills_count = gemini_own_skills["manual_skills"] + shared_skills["manual_skills"]
    gemini_skills_fm_tokens = gemini_own_skills["auto_fm_tokens"] + shared_skills["auto_fm_tokens"]
    gemini_mcp_tokens = len(gemini_mcp_names) * MCP_TOKENS_PER_SERVER
    gemini_startup = gemini_rules_tokens + gemini_skills_fm_tokens + gemini_mcp_tokens
    gemini_detected = (
        any(r["exists"] for r in gemini_rules)
        or ("gemini" in enabled and gemini_dir.is_dir())
        or gemini_own_skills["total_skills"] > 0
        or gemini_agents_count > 0
        or gemini_hooks_cfg is not None
        or bool(gemini_mcp_names)
    )

    # --- Cursor ---
    cursor_rules: List[Dict[str, Any]] = []
    if "cursor" in enabled and ws_dir is not None:
        cursor_rules.append(_file_metrics(ws_dir / ".cursorrules", "<workspace>/.cursorrules", "Cursor rules"))
    cursor_rules_lines = sum(r["lines"] for r in cursor_rules)
    cursor_rules_tokens = sum(r["tokens"] for r in cursor_rules)
    cursor_detected = any(r["exists"] for r in cursor_rules)

    clients = {
        "claude": {
            "label": CLIENT_LABELS["claude"],
            "detected": claude_detected,
            "rules_files": claude_rules,
            "rules_lines": claude_rules_lines,
            "rules_tokens": claude_rules_tokens,
            "auto_skills_count": claude_skills["auto_skills"],
            "manual_skills_count": claude_skills["manual_skills"],
            "skills_fm_tokens": claude_skills["auto_fm_tokens"],
            "agents_count": claude_agents_count,
            "hooks_count": claude_hooks_count,
            "plugins_count": claude_plugins_count,
            "mcp_servers_count": len(claude_mcp_names),
            "mcp_server_names": claude_mcp_names,
            "mcp_est_tokens": claude_mcp_tokens,
            "startup_tokens": claude_startup,
            "window_pct": round(claude_startup / CONTEXT_WINDOW * 100, 2),
        },
        "codex": {
            "label": CLIENT_LABELS["codex"],
            "detected": codex_detected,
            "rules_files": codex_rules,
            "rules_lines": codex_rules_lines,
            "rules_tokens": codex_rules_tokens,
            "auto_skills_count": shared_skills["auto_skills"],
            "manual_skills_count": shared_skills["manual_skills"],
            "skills_fm_tokens": shared_skills["auto_fm_tokens"],
            "agents_count": codex_agents_count,
            "hooks_count": codex_hooks_count,
            "plugins_count": 0,
            "mcp_servers_count": len(codex_mcp_names),
            "mcp_server_names": codex_mcp_names,
            "mcp_est_tokens": codex_mcp_tokens,
            "startup_tokens": codex_startup,
            "window_pct": round(codex_startup / CONTEXT_WINDOW * 100, 2),
        },
        "gemini": {
            "label": CLIENT_LABELS["gemini"],
            "detected": gemini_detected,
            "rules_files": gemini_rules,
            "rules_lines": gemini_rules_lines,
            "rules_tokens": gemini_rules_tokens,
            "auto_skills_count": gemini_auto_skills_count,
            "manual_skills_count": gemini_manual_skills_count,
            "skills_fm_tokens": gemini_skills_fm_tokens,
            "agents_count": gemini_agents_count,
            "hooks_count": gemini_hooks_count,
            "plugins_count": 0,
            "mcp_servers_count": len(gemini_mcp_names),
            "mcp_server_names": gemini_mcp_names,
            "mcp_est_tokens": gemini_mcp_tokens,
            "startup_tokens": gemini_startup,
            "window_pct": round(gemini_startup / CONTEXT_WINDOW * 100, 2),
        },
        "cursor": {
            "label": CLIENT_LABELS["cursor"],
            "detected": cursor_detected,
            "rules_files": cursor_rules,
            "rules_lines": cursor_rules_lines,
            "rules_tokens": cursor_rules_tokens,
            "auto_skills_count": 0,
            "manual_skills_count": 0,
            "skills_fm_tokens": 0,
            "agents_count": 0,
            "hooks_count": 0,
            "plugins_count": 0,
            "mcp_servers_count": 0,
            "mcp_server_names": [],
            "mcp_est_tokens": 0,
            "startup_tokens": cursor_rules_tokens,
            "window_pct": round(cursor_rules_tokens / CONTEXT_WINDOW * 100, 2),
        },
    }

    # --- Phase 2 Existing Inventory (read-only facts, zero secrets) ---
    large_rule_files: List[Dict[str, Any]] = []
    seen_rule_paths = set()
    for ckey, cdata in clients.items():
        for rf in cdata["rules_files"]:
            if rf["exists"] and rf["lines"] > LARGE_RULE_LINE_THRESHOLD:
                dedup = (ckey, rf["rel_path"])
                if dedup not in seen_rule_paths:
                    seen_rule_paths.add(dedup)
                    large_rule_files.append({
                        "client": ckey,
                        "label": rf["label"],
                        "rel_path": rf["rel_path"],
                        "lines": rf["lines"],
                        "tokens": rf["tokens"],
                    })

    auto_skills_inv: List[Dict[str, Any]] = []
    for item in claude_skills["items"]:
        if not item["manual_only"]:
            auto_skills_inv.append({
                "client": "claude",
                "name": item["name"],
                "fm_tokens": item["fm_tokens"],
                "body_tokens": item["body_tokens"],
                "lines": item["lines"],
                "looks_domain_specific": item["looks_domain_specific"],
            })
    for item in shared_skills["items"]:
        if not item["manual_only"]:
            auto_skills_inv.append({
                "client": "shared",
                "name": item["name"],
                "fm_tokens": item["fm_tokens"],
                "body_tokens": item["body_tokens"],
                "lines": item["lines"],
                "looks_domain_specific": item["looks_domain_specific"],
            })
    for item in gemini_own_skills["items"]:
        if not item["manual_only"]:
            auto_skills_inv.append({
                "client": "gemini",
                "name": item["name"],
                "fm_tokens": item["fm_tokens"],
                "body_tokens": item["body_tokens"],
                "lines": item["lines"],
                "looks_domain_specific": item["looks_domain_specific"],
            })

    mcp_servers_inv: List[Dict[str, Any]] = []
    for ckey in ("claude", "gemini"):
        for sname in clients[ckey]["mcp_server_names"]:
            mcp_servers_inv.append({
                "client": ckey,
                "name": sname,
                "est_tokens": MCP_TOKENS_PER_SERVER,
            })

    optimization_candidates: List[Dict[str, Any]] = []
    for rf in large_rule_files:
        est_save = max(0, round(rf["tokens"] * 0.5))
        optimization_candidates.append({
            "category": "large_rule_file",
            "client": rf["client"],
            "item": rf["rel_path"],
            "reason": f"{rf['lines']} lines (~{rf['tokens']} tokens), exceeds {LARGE_RULE_LINE_THRESHOLD}-line startup budget",
            "est_savings_tokens": est_save,
            "suggestion": "Move detailed domain instructions to an on-demand reference file and keep a compact summary in startup rules.",
        })
    for sk in auto_skills_inv:
        if sk["looks_domain_specific"]:
            optimization_candidates.append({
                "category": "domain_auto_skill",
                "client": sk["client"],
                "item": sk["name"],
                "reason": f"Auto-loaded domain skill (~{sk['fm_tokens']} startup tokens per new chat)",
                "est_savings_tokens": sk["fm_tokens"],
                "suggestion": "Add `disable-model-invocation: true` so it loads on demand while staying 100% available.",
            })
    if mcp_servers_inv:
        optimization_candidates.append({
            "category": "mcp_overhead",
            "client": "all",
            "item": f"{len(mcp_servers_inv)} MCP server(s)",
            "reason": f"Estimated ~{len(mcp_servers_inv) * MCP_TOKENS_PER_SERVER} startup tokens across configured MCP servers",
            "est_savings_tokens": 0,
            "suggestion": "Keep required MCP servers; disable unused ones only with explicit user approval.",
        })
    for ckey in ("claude", "codex", "gemini"):
        if clients[ckey]["detected"] and clients[ckey]["hooks_count"] == 0:
            optimization_candidates.append({
                "category": "missing_safety_hooks",
                "client": ckey,
                "item": f"{CLIENT_LABELS[ckey]} safety hooks",
                "reason": "0 safety hooks configured",
                "est_savings_tokens": 0,
                "suggestion": "Enable deterministic safety hooks (block_delete, command_guard, secret_guard).",
            })

    clients = {key: value for key, value in clients.items() if key in enabled}
    detected_clients = [k for k, v in clients.items() if v["detected"]]
    totals = {
        "detected_clients": detected_clients,
        "startup_tokens": sum(clients[k]["startup_tokens"] for k in detected_clients),
        "rules_lines": sum(clients[k]["rules_lines"] for k in detected_clients),
        "rules_tokens": sum(clients[k]["rules_tokens"] for k in detected_clients),
        "auto_skills_count": sum(clients[k]["auto_skills_count"] for k in detected_clients),
        "manual_skills_count": sum(clients[k]["manual_skills_count"] for k in detected_clients),
        "hooks_count": sum(clients[k]["hooks_count"] for k in detected_clients),
        "agents_count": sum(clients[k]["agents_count"] for k in detected_clients),
        "mcp_servers_count": len(mcp_servers_inv),
        "mcp_est_tokens": len(mcp_servers_inv) * MCP_TOKENS_PER_SERVER,
    }

    return {
        "schema_version": "1.0",
        "label": label,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "context_window": CONTEXT_WINDOW,
        "totals": totals,
        "clients": clients,
        "existing_inventory": {
            "large_rule_files": large_rule_files,
            "auto_skills": auto_skills_inv,
            "mcp_servers": mcp_servers_inv,
            "mcp_total_count": len(mcp_servers_inv),
            "mcp_est_total_tokens": len(mcp_servers_inv) * MCP_TOKENS_PER_SERVER,
            "optimization_candidates": optimization_candidates,
        },
    }


def _fmt_int(val: int) -> str:
    return f"{int(val):,}".replace(",", " ")


def _pct(part: float, whole: float) -> float:
    return round(part / whole * 100.0, 2) if whole else 0.0


def _delta_str(before: int, after: int, lower_is_better: bool = True) -> Tuple[str, str]:
    diff = after - before
    if diff == 0:
        return "0", "neutral"
    sign = "+" if diff > 0 else "−"
    pct_val = _pct(abs(diff), before) if before else 0.0
    suffix = f" ({sign}{pct_val:.1f}%)" if before else ""
    text = f"{sign}{_fmt_int(abs(diff))}{suffix}"
    if lower_is_better:
        tone = "good" if diff < 0 else "bad"
    else:
        tone = "good" if diff > 0 else "bad"
    return text, tone


def compute_comparison(
    before: Dict[str, Any],
    after: Dict[str, Any],
    tests: Optional[Dict[str, Any]] = None,
    phase2: Optional[Dict[str, Any]] = None,
    middle: Optional[Dict[str, Any]] = None,
    lang: str = "",
) -> Dict[str, Any]:
    lang = lang or table_words.language()
    tb = before["totals"]
    ta = after["totals"]
    tok_b = int(tb["startup_tokens"])
    tok_a = int(ta["startup_tokens"])
    saved = tok_b - tok_a
    saved_pct = _pct(saved, tok_b)

    clients_out: List[Dict[str, Any]] = []
    for ckey in after["clients"]:
        cb = before["clients"][ckey]
        ca = after["clients"][ckey]
        if not (cb["detected"] or ca["detected"]):
            continue
        sb, sa = int(cb["startup_tokens"]), int(ca["startup_tokens"])
        clients_out.append({
            "key": ckey,
            "label": CLIENT_LABELS[ckey],
            "before": sb,
            "after": sa,
            "saved": sb - sa,
            "saved_pct": _pct(sb - sa, sb),
            "auto_skills_before": int(cb["auto_skills_count"]),
            "auto_skills_after": int(ca["auto_skills_count"]),
            "manual_skills_before": int(cb["manual_skills_count"]),
            "manual_skills_after": int(ca["manual_skills_count"]),
            "hooks_before": int(cb["hooks_count"]),
            "hooks_after": int(ca["hooks_count"]),
        })

    tok_delta, tok_tone = _delta_str(tok_b, tok_a, lower_is_better=True)
    lines_diff = int(ta["rules_lines"]) - int(tb["rules_lines"])
    rtok_diff = int(ta["rules_tokens"]) - int(tb["rules_tokens"])
    rules_delta = f"{'+' if lines_diff > 0 else ('−' if lines_diff < 0 else '')}{abs(lines_diff)}|{'+' if rtok_diff > 0 else ('−' if rtok_diff < 0 else '')}{_fmt_int(abs(rtok_diff))}"
    rules_delta = say(lang, "{} lines / {} tok.", *rules_delta.split("|"))
    rules_tone = "good" if rtok_diff < 0 else ("bad" if rtok_diff > 0 else "neutral")

    auto_diff = int(ta["auto_skills_count"]) - int(tb["auto_skills_count"])
    man_diff = int(ta["manual_skills_count"]) - int(tb["manual_skills_count"])
    skills_delta = f"{'+' if auto_diff > 0 else ('−' if auto_diff < 0 else '')}{abs(auto_diff)}|{'+' if man_diff > 0 else ('−' if man_diff < 0 else '')}{abs(man_diff)}"
    skills_delta = say(lang, "{} by themselves / {} by hand", *skills_delta.split("|"))
    skills_tone = "good" if auto_diff < 0 else ("neutral" if auto_diff == 0 else "bad")

    hooks_delta, hooks_tone = _delta_str(int(tb["hooks_count"]), int(ta["hooks_count"]), lower_is_better=False)
    agents_delta, agents_tone = _delta_str(int(tb["agents_count"]), int(ta["agents_count"]), lower_is_better=False)
    mcp_delta, mcp_tone = _delta_str(int(tb["mcp_servers_count"]), int(ta["mcp_servers_count"]), lower_is_better=True)

    metrics_table = [
        {
            "metric": say(lang, "Tokens at the start of a new chat"),
            "before": _fmt_int(tok_b),
            "after": _fmt_int(tok_a),
            "delta": tok_delta,
            "tone": tok_tone,
        },
        {
            "metric": say(lang, "Rules (lines / tokens)"),
            "before": f"{_fmt_int(tb['rules_lines'])} / {_fmt_int(tb['rules_tokens'])}",
            "after": f"{_fmt_int(ta['rules_lines'])} / {_fmt_int(ta['rules_tokens'])}",
            "delta": rules_delta,
            "tone": rules_tone,
        },
        {
            "metric": say(lang, "Skills: by themselves / by hand"),
            "before": f"{tb['auto_skills_count']} / {tb['manual_skills_count']}",
            "after": f"{ta['auto_skills_count']} / {ta['manual_skills_count']}",
            "delta": skills_delta,
            "tone": skills_tone,
        },
        {
            "metric": say(lang, "Safety checks (hooks) on"),
            "before": str(tb["hooks_count"]),
            "after": str(ta["hooks_count"]),
            "delta": hooks_delta,
            "tone": hooks_tone,
        },
        {
            "metric": say(lang, "Helpers for review"),
            "before": str(tb["agents_count"]),
            "after": str(ta["agents_count"]),
            "delta": agents_delta,
            "tone": agents_tone,
        },
        {
            "metric": say(lang, "MCP servers (number / ≈ tok.)"),
            "before": f"{tb['mcp_servers_count']} / {_fmt_int(tb['mcp_est_tokens'])}",
            "after": f"{ta['mcp_servers_count']} / {_fmt_int(ta['mcp_est_tokens'])}",
            "delta": mcp_delta,
            "tone": mcp_tone,
        },
    ]

    if tests:
        passed = int(tests.get("passed", 0))
        failed = int(tests.get("failed", 0))
        status = tests.get("status") or ("passed" if failed == 0 and passed > 0 else ("failed" if failed > 0 else "skipped"))
        summary = tests.get("summary") or say(lang, "{} of {} checks passed", passed, passed + failed)
        tests_block = {"status": status, "passed": passed, "failed": failed, "summary": summary}
    else:
        tests_block = {"status": "skipped", "passed": 0, "failed": 0, "summary": say(lang, "the checks were not given")}

    p2_block = {
        "mode": (phase2 or {}).get("mode", "preserved"),
        "kept": list((phase2 or {}).get("kept", [say(lang, "Your own scripts and functions are kept")])),
        "optimized": list((phase2 or {}).get("optimized", [])),
        "declined": list((phase2 or {}).get("declined", [])),
    }

    domain_note = (phase2 or {}).get(
        "domain_note",
        say(lang, "Your own settings are not broken and work as before."),
    )
    domain_status = {
        "status": "preserved",
        "badge": say(lang, "Your own rules are kept in full"),
        "note": domain_note,
    }

    three_point = None
    if middle is not None:
        tok_m = int(middle["totals"]["startup_tokens"])
        kit_cost = tok_m - tok_b
        p2_effect = tok_a - tok_m
        three_point = {
            "baseline": tok_b,
            "phase1": tok_m,
            "phase2": tok_a,
            "kit_cost": kit_cost,
            "kit_cost_pct": _pct(kit_cost, tok_b),
            "phase2_effect": p2_effect,
            "phase2_effect_pct": _pct(p2_effect, tok_m),
        }

    result = {
        "lang": lang,
        "title": say(lang, "Start of a chat: before → after"),
        "before_label": before.get("label", "before"),
        "after_label": after.get("label", "after"),
        "before_timestamp": before.get("timestamp", ""),
        "after_timestamp": after.get("timestamp", ""),
        "context_window": int(after.get("context_window", CONTEXT_WINDOW)),
        "totals": {
            "startup_tokens_before": tok_b,
            "startup_tokens_after": tok_a,
            "saved_tokens": saved,
            "saved_pct": saved_pct,
        },
        "tests": tests_block,
        "domain_status": domain_status,
        "clients": clients_out,
        "metrics_table": metrics_table,
        "phase2": p2_block,
    }
    if three_point is not None:
        result["three_point"] = three_point
    return result


def render_inventory_markdown(snap: Dict[str, Any]) -> str:
    t = snap["totals"]
    inv = snap["existing_inventory"]
    lines = [
        f"# Audit of the context ({snap['label']}) — {snap['timestamp']}",
        "",
        "| Program | Rules (lines / tok.) | Skills by themselves / by hand | Hooks | Agents | MCP | Start (tok.) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for ckey in snap["clients"]:
        c = snap["clients"][ckey]
        if not c["detected"]:
            continue
        lines.append(
            f"| {c['label']} | {c['rules_lines']} / {c['rules_tokens']} | "
            f"{c['auto_skills_count']} / {c['manual_skills_count']} | {c['hooks_count']} | "
            f"{c['agents_count']} | {c['mcp_servers_count']} | {c['startup_tokens']} |"
        )
    lines += [
        "",
        f"The start of all programs found: **{t['startup_tokens']} tok.** "
        f"(large files of rules, >{LARGE_RULE_LINE_THRESHOLD} lines: {len(inv['large_rule_files'])}, "
        f"skills loaded by themselves: {len(inv['auto_skills'])}, MCP servers: {inv['mcp_total_count']}).",
    ]
    if inv["optimization_candidates"]:
        lines += ["", "## Candidates for phase 2 (read only)", ""]
        for cand in inv["optimization_candidates"]:
            lines.append(f"- **[{cand['category']}]** `{cand['item']}`: {cand['reason']}. {cand['suggestion']}")
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Portable startup-token & existing-setup auditor.")
    ap.add_argument("--home", type=Path, help="Home directory to scan (default: Path.home())")
    ap.add_argument("--workspace", type=Path, help="Workspace directory to scan")
    sub = ap.add_subparsers(dest="command")

    p_snap = sub.add_parser("snapshot", help="Capture read-only audit snapshot JSON")
    p_snap.add_argument("--out", type=Path, help="Output JSON path (prints JSON to stdout if omitted)")
    p_snap.add_argument("--home", type=Path, help="Home directory to scan (default: Path.home())")
    p_snap.add_argument("--workspace", type=Path, help="Workspace directory to scan")
    p_snap.add_argument("--label", default="before", help="Snapshot label (e.g. before, after)")

    p_cmp = sub.add_parser("compare", help="Compare before and after snapshots")
    p_cmp.add_argument("--before", type=Path, required=True, help="Before snapshot JSON")
    p_cmp.add_argument("--after", type=Path, required=True, help="After snapshot JSON")
    p_cmp.add_argument("--middle", type=Path, help="Optional middle snapshot JSON (after Phase 1) for a 3-point scale")
    p_cmp.add_argument("--tests-json", type=Path, help="Optional test results JSON")
    p_cmp.add_argument("--phase2-json", type=Path, help="Optional Phase 2 summary JSON")
    p_cmp.add_argument("--target", choices=("auto", "orca", "artifact", "html", "markdown"), default="auto")
    p_cmp.add_argument("--html-out", type=Path, help="Optional path to write standalone HTML")
    p_cmp.add_argument("--title", help="Override comparison title")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = _build_parser().parse_args(argv)

    if args.command == "snapshot":
        snap = scan_all(home=args.home, workspace=args.workspace, label=args.label)
        payload = json.dumps(snap, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(payload.encode("utf-8"))
            sys.stdout.write(render_inventory_markdown(snap))
        else:
            sys.stdout.write(payload)
        return 0

    if args.command == "compare":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from render_visual import emit_output, render_audit_html, render_audit_markdown

        before = json.loads(args.before.read_text(encoding="utf-8-sig"))
        after = json.loads(args.after.read_text(encoding="utf-8-sig"))
        tests = json.loads(args.tests_json.read_text(encoding="utf-8-sig")) if args.tests_json and args.tests_json.is_file() else None
        phase2 = json.loads(args.phase2_json.read_text(encoding="utf-8-sig")) if args.phase2_json and args.phase2_json.is_file() else None
        middle = json.loads(args.middle.read_text(encoding="utf-8-sig")) if args.middle and args.middle.is_file() else None
        comp = compute_comparison(before, after, tests=tests, phase2=phase2, middle=middle)
        if args.title:
            comp["title"] = args.title
        html = render_audit_html(comp)
        md = render_audit_markdown(comp)
        out = emit_output(html, md, args.target, comp["title"], args.html_out, "audit-comparison.html")
        sys.stdout.write(out)
        return 0

    # Default read-only inventory report
    snap = scan_all(home=args.home, workspace=args.workspace, label="inventory")
    sys.stdout.write(render_inventory_markdown(snap))
    return 0


if __name__ == "__main__":
    sys.exit(main())
