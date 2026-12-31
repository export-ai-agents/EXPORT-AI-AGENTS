"""Points to go back to, through Git: save the whole project before a large change and bring it back as it was.

  python -I git_point.py save "<before what>" --repo "<folder>"       save a point
  python -I git_point.py list --repo "<folder>"                       which points there are
  python -I git_point.py diff <point> --repo "<folder>"               what has changed since it
  python -I git_point.py back <point> [--file "<path>"] --consent --repo "<folder>"   bring files back, only after a "yes"
  python -I git_point.py start --consent --repo "<folder>"            turn Git on in the folder, only after a "yes"

Codes: 0 — done, 1 — not allowed or failed, 3 — there is no Git on the computer.
A point sees files not saved in Git and new files too. It does not change the branch, the commits or what is staged, and sends nothing to the internet.
Going back first saves everything as it is now. Files that were not in the point stay where they are.
If something that cannot be saved is in the way (a file from .gitignore, a key), going back refuses and changes nothing.
--repo is the folder where Git is on, not a folder inside it.
Files with keys (.env, *.pem and the like) do not get into points and are not changed by going back.
"""
import argparse
from datetime import datetime
from fnmatch import fnmatch
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REFS = "refs/kit-points/"  # neither branches nor tags: an ordinary push does not send them
SECRET = (".env", ".env.*", "*.env", ".envrc", ".npmrc", ".pypirc", ".netrc", "_netrc", ".git-credentials", "*.pem", "*.key", "*.pfx", "*.p12", "*.ppk", "*.jks", "*.keystore", "*.kdbx",
          "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", "credentials*.json", "client_secret*.json", "service-account*.json", "service_account*.json", "auth.json", "token.json", "tokens.json",
          "secrets.json", "secrets.toml", "secrets.yaml", "secrets.yml")
SAMPLE = (".env.example", ".env.sample", ".env.template", ".env.dist")  # samples without keys
LIMIT = 500_000_000  # new files heavier than this are not put into a point silently
IGNORE = "# Keys and passwords\n" + "\n".join(SECRET) + "\n" + "\n".join("!" + name for name in SAMPLE) + "\n\n# Temporary\n__pycache__/\nnode_modules/\n.venv/\n*.tmp\n.DS_Store\nThumbs.db\n"
WAIT = 300  # seconds for one Git command
SITE = "https://git-scm.com/downloads"


class Refused(Exception):
    """A reason the person can understand."""


class NoGit(Refused):
    pass


def find_git():
    """Only a full path from PATH: a program from the current folder is not taken."""
    here = Path.cwd().resolve()
    for place in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(place.strip('"'))
        if not place or not folder.is_absolute():
            continue
        found = folder / ("git.exe" if os.name == "nt" else "git")
        try:
            if found.is_file() and os.access(found, os.X_OK) and folder.resolve() != here:
                return str(found)
        except OSError:
            continue
    raise NoGit(f"There is no Git on the computer. Official page: {SITE}. In Windows: winget install --id Git.Git -e --source winget. Install only after a \"yes\"")


def is_sample(name):
    return name.rsplit("/", 1)[-1].lower() in SAMPLE


def is_secret(name):
    return not is_sample(name) and any(fnmatch(name.rsplit("/", 1)[-1].lower(), mask) for mask in SECRET)


def under(name, folders):
    return any(name == folder or name.startswith(folder + "/") for folder in folders)


def is_junction(path):
    """A Windows link to another folder. To Python before 3.12 it looks like an ordinary folder."""
    try:
        return getattr(os.lstat(path), "st_reparse_tag", 0) == 0xA0000003
    except OSError:
        return False


def names_of(raw):
    return [name for name in raw.decode("utf-8", "surrogateescape").split("\0") if name]


class Repo:
    def __init__(self, folder):
        self.git, self.top = find_git(), Path(folder).resolve()
        if not self.top.is_dir():
            raise Refused(f"No such folder: {folder}")
        found = self.run("rev-parse", "--show-toplevel", check=False)
        self.ready = found.returncode == 0
        if self.ready:
            self.top = Path(found.stdout.decode("utf-8", "surrogateescape").strip()).resolve()
        elif b"not a git repository" not in found.stderr:
            raise Refused("Git: " + found.stderr.decode("utf-8", "replace").strip()[:400])
        if self.top == Path.home().resolve() or self.top == Path(self.top.anchor):
            raise Refused(f"{self.top} is too big a folder for points. Give the folder of the project")
        if self.ready and not os.path.samefile(self.top, folder):
            raise Refused(f"Git is on not here but in a folder above: {self.top}. A point saves and brings back all of it. Ask the person; if they agree, repeat with --repo \"{self.top}\"")

    def run(self, *args, index=None, data=None, attributes=None, check=True):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(LC_ALL="C", GIT_AUTHOR_NAME="AI rules kit", GIT_AUTHOR_EMAIL="kit@localhost", GIT_COMMITTER_NAME="AI rules kit", GIT_COMMITTER_EMAIL="kit@localhost")
        if index:
            env["GIT_INDEX_FILE"] = str(index)
        if attributes:
            env["GIT_ATTR_SOURCE"] = attributes
        # Bytes as they are: line endings are not replaced, no outside programs from the settings of the folder are run.
        try:
            done = subprocess.run([self.git, "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
                                   "-c", "core.hooksPath=" + os.devnull, "-c", "core.attributesFile=" + os.devnull, "-C", str(self.top), *args],
                                  input=data if data is not None else b"", capture_output=True, env=env, timeout=None if args[0] == "checkout-index" else WAIT)
        except subprocess.TimeoutExpired:
            raise Refused(f"Git did not answer in {WAIT // 60} min: the folder is too big. The files were not changed") from None
        if check and done.returncode:
            raise Refused("Git: " + done.stderr.decode("utf-8", "replace").strip()[:400])
        return done

    def text(self, *args, **more):
        return self.run(*args, **more).stdout.decode("utf-8", "surrogateescape").strip()

    def head(self):
        done = self.run("rev-parse", "-q", "--verify", "HEAD^{commit}", check=False)
        return done.stdout.decode().strip() if done.returncode == 0 else None

    def need(self):
        if not self.ready:
            raise Refused(f"Git is not on in the folder {self.top} yet. Explain to the person what it is for and after a \"yes\": start --consent")

    def plain_bytes(self):
        """Git older than 2.41 cannot ignore .gitattributes and would change the line endings."""
        version = re.search(r"(\d+)\.(\d+)", self.text("version"))
        if version and (int(version[1]), int(version[2])) < (2, 41) and self.run("ls-files", "-c", "-o", "--exclude-standard", "-z", "--", ":(glob)**/.gitattributes").stdout:
            raise Refused(f"Git {version[0]} is old and the project has .gitattributes: the files would come back changed. Git 2.41 or newer is needed: {SITE}")

    def tree(self, place):
        """A snapshot of the folder in a separate list of files: the real list of Git is not touched. -> (snapshot, what was left out)."""
        self.plain_bytes()
        if self.text("config", "--type=bool", "core.sparseCheckout", check=False) == "true":
            raise Refused("The project uses sparse-checkout: Git does not see all files, the point would not be complete")
        new = names_of(self.run("ls-files", "-o", "--exclude-standard", "-z").stdout)
        own = [name.rstrip("/") for name in new if name.endswith("/")]  # folders with a Git of their own
        sizes = sorted(((path.stat().st_size, name) for name in new if not is_secret(name) for path in [self.top / name] if path.is_file()), reverse=True)
        if sum(size for size, _ in sizes) > LIMIT:
            raise Refused("The new files are too heavy for a point: " + ", ".join(f"{name} ({size // 1_000_000} MB)" for size, name in sizes[:3]) + ". Ask the person: add them to .gitignore?")
        index, self.empty = Path(place) / "index", self.text("mktree")
        if self.head():
            self.run("read-tree", "HEAD", index=index)
        self.run("add", "-A", "--", ".", *(f":(exclude,icase,glob)**/{mask}" for mask in SECRET), *(f":(exclude,literal){name}" for name in own), index=index, attributes=self.empty)
        samples = [name for name in {*new, *names_of(self.run("ls-files", "-z", index=index).stdout)} if is_sample(name) and not under(name, own)]
        if samples:
            self.run("update-index", "--add", "--remove", "-z", "--stdin", index=index, attributes=self.empty, data=b"".join(os.fsencode(name) + b"\0" for name in samples))
        rows = [row.split("\t", 1) for row in names_of(self.run("ls-files", "-s", "-z", index=index).stdout)]
        left = [name for _, name in rows if is_secret(name)]
        if left:
            self.run("update-index", "--force-remove", "-z", "--stdin", index=index, data=b"".join(os.fsencode(name) + b"\0" for name in left))
        nested = sorted({*own, *(name for mode, name in rows if mode.startswith("160000"))})
        return self.text("write-tree", index=index), sorted(set(left) | {name for name in new if is_secret(name)}), nested

    def points(self):
        rows = self.text("for-each-ref", "--sort=-refname", "--format=%(refname)%09%(contents:subject)", REFS).splitlines()
        return [(ref[len(REFS):], what) for ref, _, what in (row.partition("\t") for row in rows)]

    def point(self, name):
        if not re.fullmatch(r"\d{8}-\d{6}(-\d+)?", name) or name not in dict(self.points()):
            raise Refused(f"No point {name[:40]!r}. The command list shows them")
        return REFS + name

    def save(self, what, place):
        tree, secret, nested = self.tree(place)
        what = " ".join(what.split())[:200]
        if not what:
            raise Refused("Write what the point comes before")
        head = self.head()
        commit = self.text("commit-tree", tree, *(["-p", head] if head else []), "-m", what)
        stamp = name = f"{datetime.now():%Y%m%d-%H%M%S}"
        number, known = 2, dict(self.points())
        while name in known:
            name, number = f"{stamp}-{number}", number + 1
        self.run("update-ref", REFS + name, commit, "0" * len(commit))
        return name, tree, secret, nested

    def files(self, tree):
        """What the snapshot holds: name -> fingerprint of the content."""
        return {name: row.split()[2] for row, _, name in (line.partition("\t") for line in names_of(self.run("ls-tree", "-r", "-z", tree).stdout))}

    def kept(self, path, saved, mark=""):
        """Is it in the point just as it is on the disk? The content itself is compared: Git may have skipped the file or saved it changed."""
        name = path.relative_to(self.top).as_posix()
        if path.is_symlink():
            return name in saved
        if is_junction(path) or not path.is_file():
            return False
        data = path.read_bytes()
        prints = {make(b"blob %d\0" % len(data) + data).hexdigest() for make in (hashlib.sha1, hashlib.sha256)}
        if mark in prints or saved.get(name) in prints:
            return True
        # The same file, only capital and small letters of the name have changed.
        return any(other.casefold() == name.casefold() and saved[other] in prints and os.path.lexists(self.top / other) and os.path.samefile(self.top / other, path) for other in saved)

    def unsaved(self, name, mark, saved):
        """What would be lost by writing the file name: it is in its place but did not get into the point."""
        path = self.top / name
        shown = lambda item: item.relative_to(self.top).as_posix()
        for folder in reversed(list(path.relative_to(self.top).parents)[:-1]):
            above = self.top / folder
            if is_junction(above):
                return [shown(above)]  # a link to another folder: the file would be written there
            if os.path.lexists(above) and (above.is_symlink() or not above.is_dir()):
                return [] if self.kept(above, saved) else [shown(above)]
        if not os.path.lexists(path):
            return []
        if path.is_dir() and not path.is_symlink() and not is_junction(path):
            lost = []
            for root, folders, files in os.walk(path):
                links = [item for item in folders if (Path(root) / item).is_symlink() or is_junction(Path(root) / item)]
                folders[:] = [item for item in folders if item not in links]
                lost += [shown(Path(root) / item) for item in files + links if not self.kept(Path(root) / item, saved)]
            return lost
        return [] if self.kept(path, saved, mark) else [shown(path)]

    def between(self, old, new, kinds):
        return names_of(self.run("diff-tree", "-r", "-z", "--no-renames", "--name-only", f"--diff-filter={kinds}", old, new).stdout)


def tell(secret, nested):
    if secret:
        print("Files with keys were left out of the point: " + ", ".join(secret[:5]))
    if nested:
        print("Folders inside with a Git of their own and submodules were left out, they need points or copies of their own: " + ", ".join(nested[:5]))


def start(repo, consent):
    if repo.ready:
        print(f"Git is already on here: {repo.top}")
        return
    if not consent:
        raise Refused("The \"yes\" of the person is needed: the key --consent")
    repo.run("init", "-q")
    ignore = repo.top / ".gitignore"
    if not ignore.exists():
        ignore.write_text(IGNORE, encoding="utf-8")
    print(f"Git is on in the folder {repo.top}. Everything stays on this computer only.")


def back(repo, name, only, consent, place):
    ref = repo.point(name)
    if not consent:
        raise Refused("Going back changes files, the \"yes\" of the person is needed: the key --consent. Show them the diff first")
    want, there = None, repo.files(ref)
    if only is not None:
        if not only.strip():
            raise Refused("Empty --file. A path to a file or folder of the project is needed")
        path = Path(os.path.abspath(repo.top / only))
        try:
            want = path.relative_to(repo.top).as_posix()
        except ValueError:
            raise Refused("The file is not from this project") from None
    fits = lambda item: want in (None, ".") or under(item, [want])
    if want and not any(map(fits, there)):
        raise Refused(f"The point {name} has no such path: {want}. Capital and small letters must match")
    safe, now, secret, nested = repo.save(f"before going back to {name}", place)
    print(f"Everything as it was a moment ago is saved: point {safe}.")
    names = [item for item in repo.between(now, ref, "AMT") if fits(item) and not is_secret(item) and not under(item, nested)]
    saved = repo.files(now)
    lost = sorted({thing for item in names for thing in repo.unsaved(item, there[item], saved)})
    if lost:
        raise Refused(f"Going back would wipe what is in no point ({len(lost)}): " + ", ".join(lost[:5]) + ". The files were not changed. Ask the person: rename them and repeat, or bring the rest back one by one with --file")
    if names:
        index = Path(place) / "back"
        repo.run("read-tree", ref, index=index)
        repo.run("checkout-index", "-f", "-z", "--stdin", index=index, attributes=repo.empty, data=b"".join(os.fsencode(item) + b"\0" for item in names))
    gone = [item for item in repo.between(now, ref, "D") if fits(item)]
    extra = [item for item in gone if os.path.lexists(repo.top / item) and ((repo.top / item).is_symlink() or not (repo.top / item).is_dir())]
    replaced = [item for item in gone if item not in extra and not under(item, nested)]
    print(f"Files brought back: {len(names)}." if names else "Nothing to bring back: the files are the same.")
    if extra:
        print(f"Appeared after the point and stayed where they are ({len(extra)}): " + ", ".join(extra[:5]))
    if replaced:  # a folder stood in the place of a file or the other way round
        print(f"Gave way to files from the point, their copy is in point {safe} ({len(replaced)}): " + ", ".join(replaced[:5]))
    tell(secret, nested)
    print(f"Changed your mind: back {safe}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("start", "save", "list", "diff", "back"):
        sub = commands.add_parser(command)
        sub.add_argument("--repo", required=True)
        if command == "save":
            sub.add_argument("what")
        if command in ("diff", "back"):
            sub.add_argument("point")
        if command in ("start", "back"):
            sub.add_argument("--consent", action="store_true")
        if command == "back":
            sub.add_argument("--file")
    args = parser.parse_args(argv)
    try:
        repo = Repo(args.repo)
        if args.command == "start":
            start(repo, args.consent)
            return 0
        repo.need()
        with tempfile.TemporaryDirectory(prefix="kit-point-") as place:
            if args.command == "save":
                name, _, secret, nested = repo.save(args.what, place)
                print(f"Point {name} is saved: {repo.top}")
                tell(secret, nested)
            elif args.command == "list":
                print("\n".join(f"{name}  {what}" for name, what in repo.points()) or "No points yet")
            elif args.command == "diff":
                ref = repo.point(args.point)
                print(repo.text("diff", "--stat", "--no-renames", ref, repo.tree(place)[0]) or "Nothing has changed")
            else:
                back(repo, args.point, args.file, args.consent, place)
    except NoGit as exc:
        print(exc, file=sys.stderr)
        return 3
    except (Refused, OSError) as exc:
        print(f"Not done: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
