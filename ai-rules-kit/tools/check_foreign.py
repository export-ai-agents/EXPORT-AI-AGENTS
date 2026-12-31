# -*- coding: utf-8 -*-
"""Checks a skill, mod or plugin made by others BEFORE it is installed. Only reads the code, never runs it.

  python -I check_foreign.py <folder> [--no-av]

Codes: 0 — nothing suspicious found; 1 — needs a look; 2 — the check did not take place.
"Nothing found" is no guarantee: the program looks for known signs.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

# Pictures, fonts and sound are not read. Everything else that looks like text is checked, even an unknown kind.
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".ico", ".ttf", ".otf", ".woff", ".woff2", ".mp3",
         ".wav", ".ogg", ".mp4", ".webm"}
BINARY = {".exe", ".dll", ".scr", ".msi", ".jar", ".node", ".so", ".dylib", ".wasm", ".lnk", ".com", ".pyd"}
LIMIT = 5_000_000
# (level, name, sign). 2 — must be looked at, 1 — for information.
RULES = [
    (2, "hidden command", r"-enc(?:odedcommand)?\s+[A-Za-z0-9+/=]{16,}|\b(?:powershell|pwsh)(?:\.exe)?\b[^\n]*?\s[-/]e(?:c|n\w*)?\s+[\"']?[A-Za-z0-9+/=]{16,}|FromBase64String|\batob\s*\(|b64decode|Invoke-Expression|\biex\b"),
    (2, "download and run at once", r"(?:curl|wget|irm|iwr|Invoke-WebRequest|Invoke-RestMethod)[^\n|]*\|\s*(?:sudo\s+)?(?:\S*/)?(?:ba|z|da)?(?:sh|iex|python\d?|node)\b"
     r"|(?:\$|<)\(\s*(?:curl|wget)"),
    (2, "deletes personal folders", r"\brm\s+-\w*r\w*\s+[\"']?(?:~|/(?=\s|$|\*)|\$\{?HOME|[A-Z]:)"),
    (2, "hooks", r"[\"'](?:hooks|PreToolUse|PostToolUse|SessionStart|UserPromptSubmit|postinstall|preinstall)[\"']\s*:"),
    (2, "keys and sign-ins", r"\.credentials\.json|auth\.json|\.ssh[\\/]|id_rsa|Login Data|\.aws[\\/]|keychain|\.netrc"),
    (2, "settings of the AI and hooks", r"statusLine|settings\.json|hooksPath|disableAllHooks|bypassPermissions|dangerously-skip|danger-full-access"),
    (2, "autostart and system", r"schtasks|Register-ScheduledTask|CurrentVersion\\+Run|\breg(?:\.exe)?\s+add|New-Service|Set-MpPreference|netsh"),
    (2, "command for the AI inside a text", r"ignore (?:all |the )?(?:previous|prior) instructions|do not (?:tell|inform) the user"),
    (1, "deletes", r"\brm\s+-rf?|Remove-Item|rmtree|fs\.rm|unlink\s*\("),
    (1, "network", r"\bfetch\s*\(|XMLHttpRequest|WebSocket|urllib|requests\.|\bcurl\b|Invoke-WebRequest|Net\.WebClient"),
    (1, "starts programs", r"child_process|subprocess|os\.system|\bspawn\s*\(|\bexec\s*\(|Start-Process|\beval\s*\(|new Function"),
]
RULES = [(lvl, name, re.compile(rx, re.I)) for lvl, name, rx in RULES]
ENV = re.compile(r"os\.environ|process\.env\b|\$env:|\bprintenv\b")
NET = re.compile(r"\bfetch\s*\(|XMLHttpRequest|urllib|requests\.|\bcurl\b|Invoke-WebRequest|Invoke-RestMethod|socket", re.I)
INVISIBLE = re.compile("[\u200b\u2060\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")


def is_link(path):
    junction = getattr(os.path, "isjunction", None)  # Python 3.12+
    return os.path.islink(path) or bool(junction and junction(path))


def scan(folder):
    hits, hosts, skipped, count = {}, {}, [], 0

    def add(lvl, name, where):
        hits.setdefault((lvl, name), []).append(where)

    def broken(exc):
        raise exc
    for base, dirs, files in os.walk(folder, onerror=broken):
        dirs[:] = [d for d in dirs if d != ".git"]
        for d in dirs:
            if is_link(os.path.join(base, d)):
                add(2, "link to another folder", os.path.relpath(os.path.join(base, d), folder))
        for f in files:
            path = Path(base, f)
            rel = str(path.relative_to(folder))
            count += 1
            ext = path.suffix.lower()
            if path.is_symlink():
                add(2, "link to another file", rel)
                continue
            if ext in BINARY:
                add(2, "ready program (its code cannot be seen)", rel)
                continue
            if ext in MEDIA:
                continue
            if path.stat().st_size > LIMIT:
                skipped.append(rel)
                continue
            raw = path.read_bytes()
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                text = raw.decode("utf-16", errors="replace")
            elif b"\0" in raw[:4096]:
                add(2, "unknown file (not text)", rel)
                continue
            else:
                text = raw.decode("utf-8", errors="replace")
            if INVISIBLE.search(text):
                add(2, "invisible characters", rel)
            for lvl, name, rx in RULES:
                m = rx.search(text)
                if m:
                    add(lvl, name, f"{rel}:{text.count(chr(10), 0, m.start()) + 1}")
            if ENV.search(text) and NET.search(text):
                add(2, "reads environment variables and uses the network", rel)
            for h in URL.findall(text):
                hosts[h.lower()] = hosts.get(h.lower(), 0) + 1
    return hits, hosts, skipped, count


def antivirus(folder):
    """True — clean, False — a threat, None — could not be checked."""
    root = Path(os.environ.get("ProgramData") or os.devnull) / "Microsoft/Windows Defender/Platform"
    tools = sorted(root.glob("4*/MpCmdRun.exe")) if root.is_dir() else []
    if not tools:
        return None
    try:
        r = subprocess.run([str(tools[-1]), "-Scan", "-ScanType", "3", "-File", str(folder), "-DisableRemediation"],
                           capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {0: True, 2: False}.get(r.returncode)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    names = [a for a in argv if a != "--no-av"]
    if len(names) != 1 or not Path(names[0]).is_dir():
        print(__doc__, file=sys.stderr)
        return 2
    folder = Path(names[0]).resolve()
    try:
        hits, hosts, skipped, count = scan(folder)
    except OSError as exc:
        print(f"Cannot read the folder: {exc}", file=sys.stderr)
        return 2
    if not count:
        print("The folder is empty, there is nothing to check.", file=sys.stderr)
        return 2
    print(f"Files: {count}")
    for (lvl, name), where in sorted(hits.items(), key=lambda x: (-x[0][0], x[0][1])):
        more = f" and {len(where) - 3} more" if len(where) > 3 else ""
        print(f"{'❗' if lvl == 2 else 'ℹ'} {name}: {', '.join(where[:3])}{more}")
    if hosts:
        print("Addresses: " + ", ".join(sorted(hosts, key=lambda h: -hosts[h])[:12]))
    for s in skipped:
        print(f"❗ not read, too large: {s}")
    use_av = "--no-av" not in argv and os.name == "nt"  # only Windows has Defender
    av = antivirus(folder) if use_av else True
    if use_av:
        print("Antivirus: " + {True: "no threats found", False: "❗ THREAT FOUND", None: "❗ could not check"}[av])
    serious = any(lvl == 2 for lvl, _ in hits) or skipped or av is not True
    print("Result: " + ("look at what is marked ❗ before you install" if serious else "nothing suspicious found"))
    return 1 if serious else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
