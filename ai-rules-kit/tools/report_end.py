"""How a report of the assistant ends: headings with signs, three short lines, or no fixed end.

The rules carry the three lines. apply() puts the choice of the person in their place. The page, the chat questions
and the installer read the signs and the words from here. Python 3.9+ stdlib only.
"""
ENDS = ("", "headings", "lines", "none")
PARTS = ("all", "no_done", "no_undone", "needed")
# The first sign is what the author uses. "none" is a heading without a sign. No sign stands in two lists.
MARKS = {
    "problems": ("⚠️", "🔴", "🚩", "none"),
    "done": ("🟢", "✅", "👍", "none"),
    "undone": ("❌", "⚪", "⏸️", "none"),
    "needed": ("🔔", "👉", "🙋", "none"),
}
NAMES = {"problems": "Defects and risks", "done": "Done", "undone": "Not done", "needed": "Needed from you"}
MEANS = {
    "problems": "each with its state: fixed, will be fixed, or the person decides.",
    "done": "the result and the proof.",
    "undone": "what is left and why.",
    "needed": "always last, the request as one bold quote `> **…**`.",
}
HEAD = "Finish work with headings in this order, their names translated into the language of the answer. Put bullets under them and leave out an empty section."
# What is hidden must not get lost, and the assistant must not add the heading on its own.
HIDDEN = {"done": "No heading for what is done.", "undone": "No heading for what is not done: name it under the defects and risks."}
NONE = "A report has no fixed end: say in the text what is done, what is not done and why. Defects, risks and a request to the person are never left out, the request comes last."

THREE = "Finish work with three lines, named in the language of the person."
LINES = ("Done — ", "Not done — ", "Needed from you — ")
SHORT, SHORT_NEW = "no three closing lines", "no fixed end of a report"
EXAMPLE = ("- **Done:** ", "- **Not done:** ", "- **Needed from you:** ")


def check(look):
    """ValueError for anything that is not in the lists above."""
    allowed = {"parts": PARTS, **MARKS}
    if not isinstance(look, dict) or any(key not in allowed or not isinstance(value, str) or value not in allowed[key] for key, value in look.items()):
        raise ValueError("only values from CHAT_QUESTIONS.md, the step 'Report'")


def shown(look):
    """The headings in their order. Defects and the request cannot be hidden."""
    parts = look.get("parts", "all")
    return [key for key in MARKS if not (key == "done" and parts in ("no_done", "needed") or key == "undone" and parts in ("no_undone", "needed"))]


def heading(key, look):
    sign = look.get(key, MARKS[key][0])
    return "### " + ("" if sign == "none" else sign + " ") + NAMES[key]


def rule(end, look):
    """The lines of the rule. The indented ones belong to the first: together they are one rule."""
    if end == "none":
        return NONE + "\n"
    keys = shown(look)
    return "\n".join([HEAD, *(f"  `{heading(key, look)}` — {MEANS[key]}" for key in keys),
                      *(f"  {text}" for key, text in HIDDEN.items() if key not in keys)]) + "\n"


def apply(text, profile, always=False):
    """The text of the rules with the chosen end. No answer or three lines: as it is.

    always: the line with the three lines may have been left out by the person, the chosen end is added all the same.
    """
    end, look = profile.get("report_end"), profile.get("report_look") or {}
    if end not in ("headings", "none"):
        return text
    out, placed, sample = [], False, []
    for line in text.replace(SHORT, SHORT_NEW).splitlines(keepends=True):
        if THREE in line:
            before = line.replace(THREE, "").strip()
            out += [before + "\n"] * bool(before) + [rule(end, look)]
            placed = True
        elif line.startswith(EXAMPLE):
            key = ("done", "undone", "needed")[[line.startswith(e) for e in EXAMPLE].index(True)]
            said = line.split(":** ", 1)[1].strip()
            if end == "none":
                sample.append(said[0].upper() + said[1:])
            elif key in shown(look):
                sample.append(f"\n{heading(key, look)}\n" + (f"> **{said[0].upper() + said[1:]}**" if key == "needed" else f"- {said[0].upper() + said[1:]}"))
            if key == "needed":
                out.append("\n" + (" ".join(sample) if end == "none" else "\n".join(sample).strip("\n")) + "\n")
        elif not line.startswith(LINES):
            out.append(line)
    if always and not placed:
        out.append(rule(end, look))
    return "".join(out)
