"""A review for the author of the kit: gathers only allowed facts, shows them and sends nothing.

  python -I feedback.py                        show what the review will hold (writes nothing)
  python -I feedback.py --save --rating 4 --asks ok --length long --better "…" --worse "…" --finding "Harm: …"

Does not take the name, occupation, tasks and paths from the profile. Does not read texts of rules, chats, passwords, VPN data or backups.
Hides what looks personal in your own words, but does not recognise everything. So read the review before you send it.
"""
import argparse
from datetime import date
import json
from pathlib import Path
import platform
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_kit

# Only answers with ready options are taken from the profile: nothing personal can be written there.
CHOICES = {**install_kit.ANSWER_CHOICES, "vpn_module": install_kit.VPN_MODULES}
FLAGS = ("password_module", "install_hooks", "phase2_completed")
KIT_SKILLS = ("lplan", "pipeline-table", "handoff", "research", "to-spec", "to-tickets", "review-two-axes", "tdd")
ASKS = {"often": "too often", "ok": "just right", "rare": "rarely"}
LENGTH = {"short": "too short", "ok": "just right", "long": "too long"}
OLD_KINDS = {"Польза": "Benefit", "Вред": "Harm", "Противоречие": "Contradiction", "Нейтрально": "Neutral", "Не проверено": "Not checked"}  # reviews of the kits up to 1.2.0
KINDS = tuple(OLD_KINDS.values())
TEXT_LIMIT, FINDINGS_LIMIT = 500, 20
HIDDEN = "‹hidden›"


FILES = "md|py|json|cmd|ps1|html|txt|toml|exe|zip|css|js|log"
END = r"(?:(?![,;!?|\"'«»()‹›]|\.(?:\s|$)).)*"  # a path may have spaces: hide up to the end of the thought
HIDE = [re.compile(p, re.I) for p in (
    r"\b[a-z][a-z0-9+.-]{1,15}://\S+", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",  # links and mail
    r"(?<![a-z])[a-z]:[\\/]" + END, r"(?<!\w)[~.]{0,2}[\\/]\w" + END, r"\S*\w\\\w" + END, r"\S+/\S+/\S*",  # paths
    r"\b(?:sk|pk|ghp|gho|ghs|github_pat|xox[a-z]|glpat|ya29|AIza|AKIA)[\w.-]{8,}", r"(?<!\w)(?=[\w+/=-]*\d)(?=[\w+/=-]*[a-z])[\w+/=-]{16,}",  # keys
    r"(?:[0-9a-f]{0,4}:){3,}[0-9a-f:.]*", r"\+?\d(?:[ ().-]?\d){6,}",  # addresses and numbers
    r"(?<![\w.])(?:[\w-]+\.)+(?!(?:" + FILES + r")\b)[a-zа-яё]{2,}\b(?!\.\w)",  # sites
)]
SECRET = re.compile(r"(?i)\b(парол\w*|ключ\w*|токен\w*|код\w*|логин\w*|password|passwd|pass|pwd|token|key|login)(\s*[:=—–-]\s*|\s+)(\S+)")


def name_forms(name):
    """A Russian name is hidden in its other forms too: «Аня», «Ани», «Аню», «Аней»."""
    for word in {w for w in re.split(r"[\s-]+", name) if len(w) > 2}:
        stem = re.sub(r"[аяоеиуюыьйё]+$", "", word, flags=re.I)
        stem = stem if len(stem) > 1 else word
        yield rf"\b{re.escape(stem)}\w{{0,3}}\b"


def clean(text, profile, home):
    """Free text: what looks like paths, the name, addresses and keys is taken out. Better to hide too much than to miss something."""
    text = re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in str(text))).strip()[:TEXT_LIMIT * 4]
    for place in sorted({str(home), str(profile.get("workspace_root", "")), str(profile.get("quarantine_dir", ""))} - {"", "."}, key=len, reverse=True):
        for form in {place, place.replace("\\", "/")}:
            if len(form) > 3:
                text = re.sub(re.escape(form), lambda _: HIDDEN, text, flags=re.I)
    text = SECRET.sub(lambda m: m[1] + m[2] + (HIDDEN if re.search(r"[:=]", m[2]) or re.search(r"[0-9a-z]", m[3], re.I) else m[3]), text)
    for pattern in HIDE:
        text = pattern.sub(HIDDEN, text)
    name = str(profile.get("user_name", "")).strip()
    if name not in install_kit.my_settings.NO_NAMES and not install_kit.PLACEHOLDER_RE.search(name):
        for form in name_forms(name):
            text = re.sub(form, HIDDEN, text, flags=re.I)
    return re.sub(rf"(?:{HIDDEN}[\s\\/]*){{2,}}", HIDDEN + " ", text).strip()[:TEXT_LIMIT]


def relative(problem, ai_rules, home):
    """Of a full path only the place inside the kit is kept: 'DRIFT: tools/x.py'. A place we do not know: only the kind is written."""
    kind, _, place = problem.partition(": ")
    kind = re.sub(r"[^A-Za-z ()]", "", kind)[:40]
    for root, prefix in ((ai_rules, ""), (home, "~/")):
        try:
            return f"{kind}: {prefix}{Path(place.split(' (')[0]).relative_to(root).as_posix()}"
        except ValueError:
            continue
    return kind


def tokens(audit):
    out = {}
    for label in ("before", "after-phase1", "after-phase2"):
        try:
            total = json.loads((audit / f"{label}.json").read_text(encoding="utf-8"))["totals"]["startup_tokens"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(total, int):
            out[label] = total
    return out


def installs(workspace):
    """How many installations were finished and how many were cancelled."""
    folders = [p for p in (workspace / "ai-rules-backups").glob("backup-*") if p.is_dir()]
    done = sum((p / "completed").is_file() for p in folders)
    return {"done": done, "cancelled": len(folders) - done}


def collect(folder, args):
    record = json.loads((folder / "installed.json").read_text(encoding="utf-8"))
    profile = install_kit.load_profile(Path(record["profile"]))
    home, kit = Path(record["home"]), Path(record["kit_dir"])
    title = record.get("title", "")
    try:
        result = install_kit.run_phase1_verification(kit, profile, home, write_report=False)
        synced, problems = install_kit.check_installation(kit, profile, home)
        check = {"ok": synced, "failed": [c["name"] for c in result["checks"] if not c["passed"]],
                 "problems": sorted({relative(p, folder, home) for p in problems})[:40]}
    except (OSError, ValueError):
        check = {"ok": None, "failed": [], "problems": ["The check did not start: the folder of the kit is missing or was changed"]}
    choices = {key: profile[key] for key, allowed in CHOICES.items() if isinstance(profile.get(key), str) and profile[key] in allowed}
    choices.update({key: profile[key] for key in FLAGS if isinstance(profile.get(key), bool)})
    choices["clients"] = [c for c in profile.get("clients", []) if c in install_kit.CLIENT_ADAPTER_MAP]
    choices["skills"] = [s for s in profile.get("skills", []) if s in KIT_SKILLS]
    person = {"rating": args.rating, "asks": args.asks, "length": args.length}
    person.update({key: clean(getattr(args, key), profile, home) for key in ("better", "worse") if getattr(args, key)})
    findings = []
    for item in (args.finding or [])[:FINDINGS_LIMIT]:
        kind, _, text = item.partition(":")
        kind = OLD_KINDS.get(kind.strip(), kind.strip())
        if kind not in KINDS or not text.strip():
            raise ValueError("A finding is \"Kind: text\". Kinds: " + ", ".join(KINDS))
        findings.append({"kind": kind, "text": clean(text, profile, home)})
    return {"feedback": 1, "date": date.today().isoformat(), "kit": title if re.fullmatch(r"(?:VT? ?|EAIA )[\d.]{5,30}", title) else "?",
            "system": {"os": platform.system(), "release": platform.release(), "python": platform.python_version()},
            "choices": choices, "check": check, "tokens": tokens(folder / "audit"), "installs": installs(folder.parent),
            "person": {k: v for k, v in person.items() if v is not None}, "findings": findings}


def readable(data):
    person, check = data["person"], data["check"]
    lines = [f"# Review of the kit {data['kit']}", "",
             "❗ Read before you send it: the program hides personal things but does not recognise everything. Delete what should not be there right in the file, both above and in the block below.", "",
             f"- **Computer:** {data['system']['os']} {data['system']['release']}, Python {data['system']['python']}",
             "- **Programs:** " + (", ".join(data["choices"]["clients"]) or "none"),
             "- **Files of the kit:** " + {True: "all in place", False: "there are differences: " + "; ".join(check["problems"][:5]), None: check["problems"][0] if check["problems"] else "not checked"}[check["ok"]],
             "- **Checks of the guards:** " + ("failed: " + ", ".join(check["failed"]) if check["failed"] else "passed" if check["ok"] is not None else "not checked"),
             f"- **Installations:** finished {data['installs']['done']}, cancelled {data['installs']['cancelled']}",
             "- **Starting tokens:** " + (" → ".join(f"{v}" for v in data["tokens"].values()) or "not measured")]
    if "rating" in person:
        lines.append(f"- **Rating:** {person['rating']} of 5")
    if "asks" in person:
        lines.append(f"- **Asks for permission:** {ASKS[person['asks']]}")
    if "length" in person:
        lines.append(f"- **Answers:** {LENGTH[person['length']]}")
    for key, title in (("better", "Got better"), ("worse", "Gets in the way")):
        if person.get(key):
            lines.append(f"- **{title}:** {person[key]}")
    lines += [f"- **{f['kind']}:** {f['text']}" for f in data["findings"]]
    block = json.dumps(data, ensure_ascii=False, indent=1).replace("`", "\\u0060")
    return "\n".join([*lines, "", "## The same for the program of the author", "```json", block, "```", ""])


def main(argv=None, folder=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="A review for the author of the kit. Sends nothing.")
    parser.add_argument("--save", action="store_true", help="Write the file after the \"yes\" of the person")
    parser.add_argument("--rating", type=int, choices=range(1, 6))
    parser.add_argument("--asks", choices=ASKS)
    parser.add_argument("--length", choices=LENGTH)
    parser.add_argument("--better")
    parser.add_argument("--worse")
    parser.add_argument("--finding", action="append", help="\"Harm: what happened\". May be given several times")
    args = parser.parse_args(argv)
    folder = folder or Path(__file__).resolve().parent.parent
    try:
        if not (folder / "installed.json").is_file():
            raise ValueError("No record of an installation found. Run it from the folder ai-rules/tools")
        text = readable(collect(folder, args))
        if not args.save:
            print(text)
            print("The file was not written. If you agree, repeat the command with the key --save")
            return 0
        out = folder / "feedback"
        out.mkdir(exist_ok=True)
        number, target = 1, out / f"review-{date.today().isoformat()}.md"
        while target.exists():
            number += 1
            target = out / f"review-{date.today().isoformat()}-{number}.md"
        target.write_text(text, encoding="utf-8")
    except (OSError, ValueError, KeyError) as exc:
        print(f"The review was not put together: {exc}", file=sys.stderr)
        return 2
    print(f"Written: {target}\nThe file was sent nowhere. Read it and send it to the author yourself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
