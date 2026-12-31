"""Checks a published kit on a clean computer: Windows, macOS, Linux. No network, nothing outside a temporary folder.

  python -I ci/check_kit.py dist/Export-AI-Agents.zip dist/release.json
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

sys.stdout.reconfigure(encoding="utf-8")
FAILED = []


def check(title, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + title + ("" if ok else f"\n      {detail}"[:1500]))
    if not ok:
        FAILED.append(title)
    return ok


def run(script, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("ORCA_CHAT_SCRATCH_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME")}
    done = subprocess.run([sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=180, env=env)
    return done.returncode, done.stdout + done.stderr


def load(path):
    spec = importlib.util.spec_from_file_location("update_kit_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def next_release(kit_zip, title, folder, notes):
    """The same kit under the next number: enough to walk through a whole update."""
    folder.mkdir(parents=True)
    out = folder / "Export-AI-Agents.zip"
    with zipfile.ZipFile(kit_zip) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for info in old.infolist():
            raw = old.read(info)
            if info.filename == "ai-rules-kit/manifest.json":
                raw = json.dumps({**json.loads(raw), "title": title}, ensure_ascii=False).encode()
            new.writestr(info, raw)
    raw = out.read_bytes()
    card = {"title": title, "file": out.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "notes": notes}
    (folder / "release.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")


class Shelf:
    """GitHub made of folders."""
    def __init__(self, folder):
        self.folder, self.downloads = folder, []

    def releases(self):
        return [{"tag_name": p.name, "prerelease": p.name.startswith("vt"), "draft": False} for p in self.folder.iterdir()]

    def download(self, tag, name, limit, folder):
        self.downloads.append(name)
        (folder / name).write_bytes((self.folder / tag / name).read_bytes())
        return folder / name


def main(kit_zip, card_path):
    base = Path(tempfile.mkdtemp(prefix="kit-check-")).resolve()
    raw, card = Path(kit_zip).read_bytes(), json.loads(Path(card_path).read_text(encoding="utf-8"))
    check("the archive matches the description of the release", (len(raw), hashlib.sha256(raw).hexdigest()) == (card["bytes"], card["sha256"]))
    with zipfile.ZipFile(kit_zip) as archive:
        archive.extractall(base / "kit")
    kit = base / "kit" / "ai-rules-kit"
    tool, home, work, profile = kit / "tools/install_kit.py", base / "home", base / "work", base / "kit" / "profile.json"
    home.mkdir()
    (home / ".claude").mkdir()
    # The person writes in Russian: their rules, name, files and Git titles go through in Cyrillic.
    own = "# Мои правила\nНе трогать эту строку.\n"
    (home / ".claude" / "CLAUDE.md").write_text(own, encoding="utf-8")
    answers = base / "answers.json"
    answers.write_text(json.dumps({"kit_answers": 1, "clients": ["codex", "claude", "gemini"], "user_name": "Проба", "table_style": "wide",
                                   "numbers_style": "cards", "skills": ["handoff"], "updates": "ask"}, ensure_ascii=False), encoding="utf-8")
    flags = ("--profile", profile, "--home", home)
    for title, args in (("a profile out of the answers", ("--init-profile", profile, "--answers", answers, "--workspace", work)), ("a plan without writing", ("--dry-run", *flags)),
                        ("installation", ("--apply", "--consent", *flags)), ("check of the installation", ("--check", *flags))):
        code, text = run(tool, *args)
        if not check(title, code == 0, text):
            return
    rules = (home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
    check("the person's former rules are in place", own.strip() in rules)
    check("the rule about new versions is written as the person chose", "--check --daily" in rules)
    ai, tools = work / "ai-rules", work / "ai-rules" / "tools"
    check("record of the installation", json.loads((ai / "installed.json").read_text(encoding="utf-8"))["title"] == card["title"])

    (base / "wide.md").write_text("| Column | 1. A | 2. B |\n|---|---|---|\n| Point | one | two |\n", encoding="utf-8")
    (base / "cards.json").write_text(json.dumps({"title": "T", "cards": [{"name": "A", "before": 2, "after": 1}]}, ensure_ascii=False), encoding="utf-8")
    (base / "report.json").write_text(json.dumps({"title": "T", "sections": [{"heading": "S", "items": [{"name": "A", "before": 2, "after": 1}]}]}, ensure_ascii=False), encoding="utf-8")
    (base / "steps.md").write_text("# Work\n+ Step | AI\n- Second | you\n", encoding="utf-8")
    said = [run(tools / name, *args) for name, *args in (("table_theme.py", "--set", "accent=green"), ("wide_table.py", base / "wide.md"), ("compare_dashboard.py", base / "cards.json"), ("compare_report.py", base / "report.json"),
                                                         ("pipeline_view.py", base / "steps.md", "--view", "board"), ("context_audit.py", "snapshot", "--label", "after", "--out", base / "snap.json"))]
    check("the programs of tables and of the measurement work", not any(code for code, _ in said), "\n".join(text for code, text in said if code))

    code, text = run(tools / "feedback.py", "--rating", 4, "--worse", f"Путь {work} и почта a.b" + chr(64) + "example.com")
    check("review: shown, not written, no paths and no mail", code == 0 and not (ai / "feedback").exists() and str(base) not in text and "example.com" not in text and "Проба" not in text, text)

    draft = work / "черновик 1.txt"
    draft.write_text("нужное", encoding="utf-8")
    moved, _ = run(tools / "to_delete.py", draft, "--why", "проверка")
    gone = not draft.exists()
    returned, text = run(tools / "to_delete.py", "--back", draft.name)
    check("an unneeded file goes to the folder TO DELETE and comes back", (moved, gone, returned) == (0, True, 0) and draft.read_text(encoding="utf-8") == "нужное", text)
    project = work / "проект"
    project.mkdir()
    (project / "a.txt").write_bytes(b"one\n")
    steps = [run(tools / "git_point.py", "start", "--consent", "--repo", project), run(tools / "git_point.py", "save", "правкой", "--repo", project)]
    (project / "a.txt").write_bytes(b"two\n")
    steps.append(run(tools / "git_point.py", "back", *steps[1][1].split()[1:2], "--consent", "--repo", project))
    check("a Git restore point brings the file back", not any(code for code, _ in steps) and (project / "a.txt").read_bytes() == b"one\n", "\n".join(text for _, text in steps))

    settings = [subprocess.run(["git", "config", key, value], cwd=project, capture_output=True).returncode for key, value in (("user.name", "T"), ("user.email", "t" + chr(64) + "localhost"))]
    code, text = run(tools / "commit_title.py", "install", "--repo", project, "--code", "SITE", "--consent")
    done = subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "140: проба"], cwd=project, capture_output=True, text=True, encoding="utf-8")
    found, title = run(tools / "commit_title.py", "find", "SITE/140", "--repo", project)
    check("title of a Git record by its number", (settings, code, done.returncode, found) == ([0, 0], 0, 0, 0) and "SITE-A001 · P0/140 · проба" in title, text + done.stderr + title)

    # After V comes EAIA: the walk from the old numbers to the new ones is checked as well.
    line, digits = re.fullmatch(r"(VT |V|EAIA )([\d.]+)", card["title"]).groups()
    parts = digits.split(".")
    newer = ("VT " if line == "VT " else "EAIA ") + ".".join([*parts[:-1], str(int(parts[-1]) + 1)])
    next_release(kit_zip, newer, base / "shelf" / newer.replace(" ", "").lower(), ["A trial update"])
    update, shelf = load(tools / "update_kit.py"), Shelf(base / "shelf")
    update.open_source = lambda: shelf
    check("the new version is found", update.main(["--check", "--no-open"], ai) == 10)
    pages = list((work / "ai-rules-updates").glob("*/update.html"))
    check("the page of changes is made", len(pages) == 1 and "A trial update" in pages[0].read_text(encoding="utf-8"))
    exact = f'{newer}@{json.loads((next(shelf.folder.iterdir()) / "release.json").read_text(encoding="utf-8"))["sha256"][:16]}'
    check("without a yes nothing is installed", update.main(["--install", exact], ai) == 2 and "Export-AI-Agents.zip" not in shelf.downloads)
    check("update after a yes", update.main(["--install", exact, "--consent"], ai) == 0 and json.loads((ai / "installed.json").read_text(encoding="utf-8"))["title"] == newer)
    check("nothing newer is left", update.main(["--check", "--no-open"], ai) == 0)
    check("return of the former version", update.main(["--undo", "--consent"], ai) == 0 and json.loads((ai / "installed.json").read_text(encoding="utf-8"))["title"] == card["title"])
    code, text = run(tool, "--check", *flags)
    check("after the return everything is in place", code == 0, text)
    check("the person's rules lived through the update and the return", own.strip() in (home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
    print("RESULT:", f"{len(FAILED)} failed" if FAILED else "all passed")
    sys.exit(bool(FAILED))
