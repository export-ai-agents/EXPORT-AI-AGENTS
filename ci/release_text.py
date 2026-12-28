"""Text of a release. The tag and the number inside the archive must be the same."""
import json
import os
from pathlib import Path
import sys

sys.stdout.reconfigure(encoding="utf-8")
only_title = sys.argv[1] == "--title"
tag, card = sys.argv[-2], json.loads(Path(sys.argv[-1]).read_text(encoding="utf-8"))
if card["title"].replace(" ", "").lower() != tag:
    sys.exit(f"Tag {tag} does not match {card['title']}")
if only_title:
    print(card["title"])
else:
    parts = [(name, card.get("changes", {}).get(key)) for key, name in (("new", "Новое"), ("changed", "Изменилось"), ("fixed", "Исправлено"))]
    lines = [line for name, rows in parts if rows for line in ("### " + name, *("- " + row["title"] + (f'. Было: {row["was"]}. Стало: {row["now"]}' if "was" in row else "") for row in rows))]
    # The cover of the version stands on top, the changes below it.
    picture = Path(__file__).resolve().parents[1] / "images" / (tag + ".png")
    cover = [f"![{card['title']}](https://github.com/{os.environ['REPO']}/raw/{tag}/images/{tag}.png)", ""] if picture.is_file() and os.environ.get("REPO") else []
    print("\n".join([*cover, "## Что нового", *(lines or ["- " + n for n in card["notes"]]), "", f"SHA-256 архива: `{card['sha256']}`"]))
