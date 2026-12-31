"""Words of the table programs in the language of the person. The programs think in English, table_words.json holds the translations.

An English key may carry a note of NOTE in brackets, "After (report)": the same English word has several translations. The note is never shown.
The language: letters of the data first (a Russian table gets Russian words), then the language of answers the person chose.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CYRILLIC = re.compile("[\u0400-\u04ff]")
try:
    DATA = json.loads((HERE / "table_words.json").read_text(encoding="utf-8"))
except (OSError, ValueError):  # a program copied without the file still works, in English
    DATA = {"languages": [], "words": {}, "en": {}, "aliases": {}, "marks": {}}
NOTE = re.compile(r" \((?:will be|report|step|decision|score)\)$")
CYRILLIC_LANGUAGES = ("ru", "uk", "kk")
KEYS = "keys"  # the build of the start page wants the keys themselves: the page translates them


def chosen(home=HERE.parent):
    """The language of answers from the profile of the installed kit; "" when nothing is installed."""
    try:
        profile = json.loads((home / "installed.json").read_text(encoding="utf-8-sig"))["profile"]
        found = json.loads(Path(profile).read_text(encoding="utf-8-sig")).get("language")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""
    return found if found == "en" or found in DATA["languages"] else ""


def language(text=None):
    """The language for this text. No text: the choice of the person."""
    mine = chosen()
    if text is None:
        return mine or "en"
    if CYRILLIC.search(text):
        return mine if mine in CYRILLIC_LANGUAGES else "ru"
    return "en" if mine in CYRILLIC_LANGUAGES else mine or "en"


def texts(value):
    """Every string of the data, glued together."""
    if isinstance(value, dict):
        return "\n".join(map(texts, value.values()))
    if isinstance(value, (list, tuple)):
        return "\n".join(map(texts, value))
    return value if isinstance(value, str) else ""


def say(lang, key, *values):
    if lang == KEYS:
        found = key
    elif lang in DATA["languages"] and key in DATA["words"]:
        found = DATA["words"][key][DATA["languages"].index(lang)]
    else:
        found = DATA["en"].get(key) or NOTE.sub("", key)
    for value in values:  # not format(): the text of the person may hold braces
        head, gap, tail = found.partition("{}")
        found = head + "\0" + tail if gap else found
    for value in values:
        found = found.replace("\0", str(value).replace("\0", ""), 1)
    return found


def table(lang):
    """All words of one language, for the pages that build themselves in the browser."""
    return {key: say(lang, key) for key in DATA["words"]}


def translate_html(page, lang):
    """The fixed texts of a page template: a text between tags that is a key becomes the word of the language."""
    keys = {**{NOTE.sub("", key): key for key in DATA["words"]}, **{key: key for key in DATA["words"]}}

    def one(match):
        core = match[1].strip()
        return ">" + match[1].replace(core, say(lang, keys[core])) + "<" if core in keys else match[0]
    head, body, rest = page.partition("<body")
    fixed, script, code = rest.partition("<script")
    return head.replace('<html lang="en"', f'<html lang="{lang}"', 1) + body + re.sub(r">([^<>]+)<", one, fixed) + script + code
