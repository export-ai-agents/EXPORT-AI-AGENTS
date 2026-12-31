"""Instead of deleting: moves what is not needed to the folder "to delete" and writes down what came from where. Only the person empties the folder.

  python -I to_delete.py "<path>" ["<path>" …] --why "<reason>"     move
  python -I to_delete.py --back "<name in the folder>"             put back where it was
  python -I to_delete.py --list                                    what is in the folder

Codes: 0 — done, 1 — not allowed or failed. Overwrites nothing, deletes nothing itself.
"""
import argparse
from datetime import datetime
import errno
import os
from pathlib import Path
import shutil
import sys

BOX = Path("{{QUARANTINE_DIR}}")
LOG = Path("{{QUARANTINE_LOG}}")
WORKSPACE = Path("{{WORKSPACE_ROOT}}")
HEAD = "# To delete\n\nThe AI only moves things here. The person empties the folder.\n\n| Date | What | From | Reason |\n|---|---|---|---|\n"


class Refused(Exception):
    """A reason the person can understand."""


def full(value):
    """The full path. The last link is not followed: the link itself is moved, not what it points to."""
    path = Path(os.path.abspath(os.path.expanduser(str(value))))
    return path.parent.resolve() / path.name


def inside(path, folder):
    return path == folder or folder in path.parents


def check(path):
    if not os.path.lexists(path):
        raise Refused(f"No such file or folder: {path}")
    box = BOX.resolve()
    if inside(path, box):
        raise Refused(f"Already in the folder \"to delete\": {path}. Only the person deletes")
    keep = [box, LOG.resolve(), Path.home().resolve(), WORKSPACE.resolve(), Path(__file__).resolve()]
    keep += [Path(os.environ[name]).resolve() for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(name)]
    if path == Path(path.anchor) or any(inside(place, path) for place in keep):
        raise Refused(f"This folder must not be moved, it holds things that are needed: {path}")
    system = [Path(os.environ[name]).resolve() for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)") if os.environ.get(name)]
    if os.name != "nt":
        system = [Path(p) for p in ("/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/System", "/Library", "/Applications")]
    if any(inside(path, place) or inside(path, place.resolve()) for place in system):  # in macOS /etc is a link to /private/etc
        raise Refused(f"This is a system file: {path}")
    if any(c in str(path) for c in "|\n\r`"):
        raise Refused(f"The name has a character that would spoil the journal: {path!s}")


def free(name):
    """A free name in the folder: the files already there are not touched."""
    path, number = BOX / name, 2
    while os.path.lexists(path) or path.name.casefold() == LOG.name.casefold():  # the name of the journal is always taken
        path, number = BOX / f"{Path(name).stem} ({number}){Path(name).suffix}", number + 1
    return path


def move(source, target):
    """On one disk only a rename: a folder in use stays whole, not half moved."""
    try:
        os.rename(source, target)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        if getattr(os.lstat(source), "st_reparse_tag", 0) == 0xA0000003:
            raise Refused(f"This is a link to another folder (junction), it cannot be moved to another disk: {source}") from None
        shutil.move(str(source), str(target))


def note(name, origin, why):
    if not LOG.is_file():
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text(HEAD, encoding="utf-8")
    text = LOG.read_text(encoding="utf-8")
    why = " ".join(why.split()).replace("|", "/")[:300]
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(("" if text.endswith("\n") else "\n") + f"| {datetime.now():%Y-%m-%d %H:%M} | `{name}` | `{origin}` | {why} |\n")


def put(values, why):
    if not why.strip():
        raise Refused("A reason is needed: --why")
    paths = [full(value) for value in values]
    for path in paths:  # check all of them first, then move
        check(path)
    if any(a != b and inside(a, b) for a in paths for b in paths) or len(set(paths)) != len(paths):
        raise Refused("One path is inside another or is given twice")
    BOX.mkdir(parents=True, exist_ok=True)
    for path in paths:
        target = free(path.name)
        # The entry comes before the move: if it breaks off, the journal shows what was going and from where.
        note(target.name, path, why)
        try:
            move(path, target)
        except (Refused, OSError, shutil.Error):
            if os.path.lexists(target):  # another disk: the copy is here, but the old place is not empty yet or the copy is not complete
                note(target.name, path, "The move broke off: a part is here, a part may be at the old place. The person needs both")
                raise Refused(f"The move broke off. There are both {target} and {path}: touch nothing there, show the person") from None
            note(target.name, path, "NOT moved: an error, the line above does not count")
            raise
        print(f"Moved: {path} -> {target}")
    print(f"Journal: {LOG}. Only the person deletes. To put back: --back \"<name>\"")


def back(name):
    if name in ("", ".", "..") or Path(name).name != name:
        raise Refused("Only a name from the folder \"to delete\" is needed, without a path")
    source = BOX / name
    if not os.path.lexists(source):
        raise Refused(f"Not in the folder: {name}")
    rows = [line.split("|") for line in LOG.read_text(encoding="utf-8").splitlines()] if LOG.is_file() else []
    origins = [row[3].strip().strip("`") for row in rows if len(row) >= 5 and row[2].strip().strip("`") == name]
    if not origins:
        raise Refused(f"The journal does not say where {name} came from. Ask the person where to put it")
    origin = Path(origins[-1])
    if not origin.is_absolute() or os.path.lexists(origin):
        raise Refused(f"The old place is taken: {origin}. Nothing is overwritten")
    origin.parent.mkdir(parents=True, exist_ok=True)
    move(source, origin)
    note(name, BOX / name, f"put back: {origin}")
    print(f"Put back: {origin}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--why", default="")
    parser.add_argument("--back", metavar="NAME")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.list:
            names = sorted(p.name for p in BOX.iterdir() if p != LOG) if BOX.is_dir() else []
            print("\n".join(names) or "Empty")
        elif args.back is not None:
            back(args.back)
        elif args.paths:
            put(args.paths, args.why)
        else:
            parser.error("A path is needed")
    except (Refused, OSError, shutil.Error) as exc:
        print(f"Not done: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
