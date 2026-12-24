# -*- coding: utf-8 -*-
"""Проверка чужого навыка, мода или плагина ДО установки. Чужой код не запускает, только читает.

  python -I check_foreign.py <папка> [--no-av]

Коды: 0 — подозрительного не найдено; 1 — нужно посмотреть; 2 — проверка не состоялась.
«Не найдено» — не гарантия: программа ищет известные признаки.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

# Картинки, шрифты и звук не читаем. Всё остальное, что похоже на текст, проверяем, даже незнакомое.
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".ico", ".ttf", ".otf", ".woff", ".woff2", ".mp3",
         ".wav", ".ogg", ".mp4", ".webm"}
BINARY = {".exe", ".dll", ".scr", ".msi", ".jar", ".node", ".so", ".dylib", ".wasm", ".lnk", ".com", ".pyd"}
LIMIT = 5_000_000
# (уровень, название, признак). 2 — смотреть обязательно, 1 — для сведения.
RULES = [
    (2, "скрытая команда", r"-enc(?:odedcommand)?\s+[A-Za-z0-9+/=]{16,}|\b(?:powershell|pwsh)(?:\.exe)?\b[^\n]*?\s[-/]e(?:c|n\w*)?\s+[\"']?[A-Za-z0-9+/=]{16,}|FromBase64String|\batob\s*\(|b64decode|Invoke-Expression|\biex\b"),
    (2, "скачать и сразу запустить", r"(?:curl|wget|irm|iwr|Invoke-WebRequest|Invoke-RestMethod)[^\n|]*\|\s*(?:sudo\s+)?(?:\S*/)?(?:ba|z|da)?(?:sh|iex|python\d?|node)\b"
     r"|(?:\$|<)\(\s*(?:curl|wget)"),
    (2, "удаление личных папок", r"\brm\s+-\w*r\w*\s+[\"']?(?:~|/(?=\s|$|\*)|\$\{?HOME|[A-Z]:)"),
    (2, "хуки", r"[\"'](?:hooks|PreToolUse|PostToolUse|SessionStart|UserPromptSubmit|postinstall|preinstall)[\"']\s*:"),
    (2, "ключи и входы", r"\.credentials\.json|auth\.json|\.ssh[\\/]|id_rsa|Login Data|\.aws[\\/]|keychain|\.netrc"),
    (2, "настройки ИИ и хуки", r"statusLine|settings\.json|hooksPath|disableAllHooks|bypassPermissions|dangerously-skip|danger-full-access"),
    (2, "автозапуск и система", r"schtasks|Register-ScheduledTask|CurrentVersion\\+Run|\breg(?:\.exe)?\s+add|New-Service|Set-MpPreference|netsh"),
    (2, "команда для ИИ внутри текста", r"ignore (?:all |the )?(?:previous|prior) instructions|do not (?:tell|inform) the user"),
    (1, "удаление", r"\brm\s+-rf?|Remove-Item|rmtree|fs\.rm|unlink\s*\("),
    (1, "сеть", r"\bfetch\s*\(|XMLHttpRequest|WebSocket|urllib|requests\.|\bcurl\b|Invoke-WebRequest|Net\.WebClient"),
    (1, "запуск программ", r"child_process|subprocess|os\.system|\bspawn\s*\(|\bexec\s*\(|Start-Process|\beval\s*\(|new Function"),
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
                add(2, "ссылка на другую папку", os.path.relpath(os.path.join(base, d), folder))
        for f in files:
            path = Path(base, f)
            rel = str(path.relative_to(folder))
            count += 1
            ext = path.suffix.lower()
            if path.is_symlink():
                add(2, "ссылка на другой файл", rel)
                continue
            if ext in BINARY:
                add(2, "готовая программа (код не виден)", rel)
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
                add(2, "непонятный файл (не текст)", rel)
                continue
            else:
                text = raw.decode("utf-8", errors="replace")
            if INVISIBLE.search(text):
                add(2, "невидимые знаки", rel)
            for lvl, name, rx in RULES:
                m = rx.search(text)
                if m:
                    add(lvl, name, f"{rel}:{text.count(chr(10), 0, m.start()) + 1}")
            if ENV.search(text) and NET.search(text):
                add(2, "читает переменные среды и ходит в сеть", rel)
            for h in URL.findall(text):
                hosts[h.lower()] = hosts.get(h.lower(), 0) + 1
    return hits, hosts, skipped, count


def antivirus(folder):
    """True — чисто, False — угроза, None — проверить не удалось."""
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
        print(f"Не смог прочитать папку: {exc}", file=sys.stderr)
        return 2
    if not count:
        print("Папка пустая, проверять нечего.", file=sys.stderr)
        return 2
    print(f"Файлов: {count}")
    for (lvl, name), where in sorted(hits.items(), key=lambda x: (-x[0][0], x[0][1])):
        more = f" и ещё {len(where) - 3}" if len(where) > 3 else ""
        print(f"{'❗' if lvl == 2 else 'ℹ'} {name}: {', '.join(where[:3])}{more}")
    if hosts:
        print("Адреса: " + ", ".join(sorted(hosts, key=lambda h: -hosts[h])[:12]))
    for s in skipped:
        print(f"❗ не прочитан, слишком большой: {s}")
    use_av = "--no-av" not in argv and os.name == "nt"  # Defender есть только в Windows
    av = antivirus(folder) if use_av else True
    if use_av:
        print("Антивирус: " + {True: "угроз не найдено", False: "❗ НАЙДЕНА УГРОЗА", None: "❗ проверить не удалось"}[av])
    serious = any(lvl == 2 for lvl, _ in hits) or skipped or av is not True
    print("Итог: " + ("нужно посмотреть отмеченное ❗ до установки" if serious else "подозрительного не найдено"))
    return 1 if serious else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
