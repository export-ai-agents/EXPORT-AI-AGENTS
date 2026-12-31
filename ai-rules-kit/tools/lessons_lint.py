"""Checks the short list of lessons and sums up what repeats in the archive."""
import argparse
from collections import Counter, deque
from pathlib import Path
import re
import sys

RULES = Path(__file__).resolve().parents[1] / "lessons"
STALE = ("claude-mem", "work_state_write", r"\bherdr\b", "`!!`")
MARKER = re.compile(r"\[x(\d+)\]", re.I)
TOPIC = re.compile(r"^\s*(?:[-*]\s*)?(?:\[\d{4}-\d{2}-\d{2}\]\s*)?\[(?!x\d+\]|\d{4}-\d{2}-\d{2}\])([^\]]+)\]")
SKIP = set("перед после через только нужно нельзя этого чтобы если когда файл файлы файла папку папке всегда сначала потом проверять проверить запуск запускать работы брать сразу правки целиком файлов команды время правила вместо другие своих можно делать каждый "
           "about after again always before check command commands could every files first folder never other project rules should start their there these thing under using where which while without write".split())


def archive_summary(path):
    markers = Counter()
    communication = 0
    recent = deque(maxlen=60)
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            line = line.casefold()
            markers.update(int(n) for n in MARKER.findall(line))
            communication += "[communication]" in line or "[общение]" in line  # the second is the topic of the kits up to 1.1.0
            recent.append(line)

    topics = Counter()
    for line in recent:
        match = TOPIC.match(line)
        if match:
            topics[match[1].strip()] += 1
        elif not line.startswith(("#", "- ищи в архиве")):
            # Old entries without tags. A word counts once in a line.
            words = re.findall(r"\b[^\W\d_][\w-]{4,}\b", line)
            keywords = set(words) - SKIP
            tools = {word for word in keywords if re.search("[a-z]", word)}
            topics.update(sorted(tools or keywords))
    top = [f"{topic} ×{n}" for topic, n in topics.most_common(5) if n >= 2]
    counts = ", ".join(f"[x{n}] ×{count}" for n, count in sorted(markers.items()))
    return [
        f"- Archive: [xN] marks {sum(markers.values())} ({counts or 'none'}), [communication] lines {communication}.",
        f"- Repeated in the last 60 lines, for an automatic check or the archive: {', '.join(top) or 'none'}.",
    ]


def validate(raw: bytes, max_lines=40, max_bytes=5120):
    lines = raw.decode('utf-8-sig').splitlines()
    errors = []
    if len(lines) > max_lines:
        errors.append("Too many lines")
    if len(raw) > max_bytes:
        errors.append("Too many bytes")
    for number, line in enumerate(lines, 1):
        for pattern in STALE:
            match = re.search(pattern, line, re.I)
            if match:
                errors.append(f"Line {number}: out of date, {match.group()}")
    return len(lines), errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lessons", type=Path, default=RULES / "Lessons.md")
    parser.add_argument("--archive", type=Path, default=RULES / "Lessons-archive.md")
    parser.add_argument("--max-lines", type=int, default=40)
    parser.add_argument("--max-bytes", type=int, default=5120)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    try:
        raw = args.lessons.read_bytes()
        count, errors = validate(raw, args.max_lines, args.max_bytes)
        summary = archive_summary(args.archive) if args.archive.exists() else []
    except (OSError, UnicodeError) as exc:
        print(f"Cannot read: {exc}", file=sys.stderr)
        return 2

    print("### Check of Lessons.md")
    print(f"- Lines {count}/{args.max_lines}, bytes {len(raw)}/{args.max_bytes}.")
    for message in errors or ["Nothing wrong"]:
        print(f"- {message}.")
    print(*summary, sep="\n")
    return int(args.strict and bool(errors))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
