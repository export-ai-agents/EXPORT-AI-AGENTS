"""A new version of the kit: check, show, install after a "yes", go back to the former one.

  python -I update_kit.py --check            is there a new version (codes: 0 no, 10 yes, 3 could not find out, 2 error)
  python -I update_kit.py --check --daily    the same for the AI: once a day at most, silent without news
  python -I update_kit.py --install "EAIA 1.0.2@<print>" --consent   install exactly the archive that was shown, only after a "yes"
  python -I update_kit.py --undo --consent   go back to the former version
  python -I update_kit.py --settings         "my settings": what is chosen, what was changed by hand, what was not asked yet
  python -I update_kit.py --ask              for the person: asks and installs by itself
  python -I update_kit.py --settings --question addressing   open the page at this setting
  The key --no-open: write the page "what has changed" but do not open it. With --settings there is no page, only the list.

Installs nothing by itself and sends no data anywhere: it only reads the list of releases on GitHub.
If the repository is private, a sign-in to GitHub through the program gh is needed. This program neither reads nor keeps passwords and keys.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

REPO = "export-ai-agents/Export-AI-Agents"  # "owner/repository" on GitHub
ASSET, CARD = "Export-AI-Agents.zip", "release.json"
LIMIT_ZIP, LIMIT_TEXT = 30_000_000, 2_000_000
QUIET, REMIND = timedelta(hours=20), timedelta(days=7)
INSTALL_SECONDS = 900
NEW, UNKNOWN = 10, 3
NUMBER = r"(?:0|[1-9]\d{0,4})"
TITLE = re.compile(rf"(?:VT ?(?P<test>{NUMBER}(?:\.{NUMBER}){{3}})|EAIA ?(?P<eaia>{NUMBER}(?:\.{NUMBER}){{2}})|V(?P<release>{NUMBER}(?:\.{NUMBER}){{2}}))", re.I)
# What has changed: sections of the release notes and how many items of each fit on the page.
PARTS = {"new": ("New", 12), "changed": ("Changed", 24), "fixed": ("Fixed", 18)}
CARDS = 12  # so many skipped versions are read, older ones are not needed
PAGE, SLOT = "update-page.html", "const UPDATE = null;"
# The installer prints these words. The updaters of 1.1.0 and 1.2.0 know them only in Russian, see for_old_updater() there.
NEW_QUESTIONS, COPIES, CONFLICT = "New setup questions", "Copies of the former files", "Conflict with a local file"
FORMER_WORDS = {NEW_QUESTIONS: "Новых вопросов настройки", COPIES: "Копии прежних файлов", CONFLICT: "Конфликт с локальным файлом"}


class UpdateError(Exception):
    """A reason the person understands. No traceback."""


class AccessError(UpdateError):
    """No program gh or no sign-in. It will not pass by itself, so the person learns it at once, not in a week."""


# ---------- numbers ----------
# EAIA 1.2.3 is a release. Numbers before it: V1.2.3 — a release, VT 1.2.3.4 — the fourth trial of the coming V1.2.3. So any trial is older than the release with the same three figures.
# EAIA started again from 1.0.1, so the line comes first in the key: any EAIA is newer than all V and VT.

def parse_title(text):
    """'VT 1.0.0.0' or the tag 'vt1.0.0.0' -> ('VT 1.0.0.0', 'test', key to compare)."""
    found = TITLE.fullmatch(text.strip()) if isinstance(text, str) else None
    if not found:
        raise UpdateError(f"Unclear version number: {str(text)[:30]!r}. It has to look like \"EAIA 1.0.1\"")
    if found["test"]:
        numbers = tuple(map(int, found["test"].split(".")))
        return "VT " + found["test"], "test", (0, *numbers[:3], 0, numbers[3])
    if found["eaia"]:
        return "EAIA " + found["eaia"], "release", (1, *map(int, found["eaia"].split(".")), 1, 0)
    return "V" + found["release"], "release", (0, *map(int, found["release"].split(".")), 1, 0)


def tag_of(title):
    return parse_title(title)[0].replace(" ", "").lower()


# ---------- what is installed now ----------

def installed(folder):
    path = folder / "installed.json"
    if not path.is_file():
        raise UpdateError("The record of the installation (installed.json) is not found. Update the kit from the archive by START_HERE.md")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or any(not isinstance(data.get(k), str) for k in ("title", "profile", "home", "kit_dir")):
        raise UpdateError("The record of the installation is damaged. Update the kit from the archive by START_HERE.md")
    parse_title(data["title"])
    return data


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------- GitHub ----------

def _get(url, limit):
    request = urllib.request.Request(url, headers={"User-Agent": "ai-rules-kit", "Accept": "application/vnd.github+json" if "api." in url else "*/*"})
    with urllib.request.urlopen(request, timeout=15) as answer:
        raw = answer.read(limit + 1)
    if len(raw) > limit:
        raise UpdateError("The file on GitHub is larger than the kit ever is. Not downloaded")
    return raw


def find_gh():
    """Only from PATH and only a full path. The usual search of Windows looks in the current folder first: a project of others could plant its own gh there."""
    here, home = Path.cwd().resolve(), Path.home().resolve()
    trap = here if here != home and here not in home.parents and here != Path(here.anchor) else None  # the home folder is no project of others
    for place in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(place.strip('"'))
        if not place or not folder.is_absolute():
            continue
        found = folder / ("gh.exe" if os.name == "nt" else "gh")
        try:
            if found.is_file() and os.access(found, os.X_OK) and (trap is None or trap not in (folder.resolve(), *folder.resolve().parents)):
                return str(found)
        except OSError:
            continue
    return None


def _gh(*args):
    gh = find_gh()
    if not gh:
        raise AccessError("The repository of the kit is private, and the program GitHub CLI (gh) is not on this computer. Install it from cli.github.com, sign in with the command "
                          "gh auth login --web under the account the author has invited, and restart the program of the AI")
    try:
        done = subprocess.run([gh, *args], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise UpdateError("GitHub did not answer in 2 minutes") from None
    if done.returncode:
        # The sign-in is mentioned only when gh itself gave that reason: a failure of the network, a proxy or a limit of requests is not cured by it.
        refused = done.returncode == 4 or re.search(rb"gh auth login|HTTP 40[134]\b|Bad credentials|Could not resolve to a Repository", done.stderr)
        if not refused or b"rate limit" in done.stderr.lower():
            raise UpdateError("GitHub does not answer now. Check the internet or the VPN")
        raise AccessError("The repository of the kit is private, and the sign-in to GitHub did not fit. Accept the invitation of the author and sign in under the same account: "
                          "gh auth login --web. gh auth status shows who is signed in now")
    return done.stdout


class GitHub:
    """First without a sign-in. A public repository answers, a private one pretends not to exist: then through gh."""

    def __init__(self, repo):
        self.repo, self.private = repo, False

    def releases(self):
        address = f"repos/{self.repo}/releases?per_page=50"
        try:
            raw = _get("https://api.github.com/" + address, LIMIT_TEXT)
        except urllib.error.HTTPError as exc:
            if exc.code not in (401, 403, 404):
                raise
            self.private, raw = True, _gh("api", address)
        return json.loads(raw)

    def download(self, tag, name, limit, folder):
        target = folder / name
        if self.private:
            _gh("release", "download", tag, "--repo", self.repo, "--pattern", name, "--dir", str(folder))
        else:
            target.write_bytes(_get(f"https://github.com/{self.repo}/releases/download/{tag}/{name}", limit))
        if not target.is_file() or target.stat().st_size > limit:
            raise UpdateError(f"The file {name} was not downloaded or is too large")
        return target


def open_source():
    if not REPO:
        raise UpdateError("This build has no address of releases yet. The author of the kit gives the new version")
    return GitHub(REPO)


def newer(releases, channel, current):
    """Numbers of releases of the channel newer than the present one, the newest first. An ordinary person does not see trial versions."""
    found = {}
    for item in releases if isinstance(releases, list) else []:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        try:
            title, kind, key = parse_title(str(item.get("tag_name", "")))
        except UpdateError:
            continue
        if channel != "test" and (kind == "test" or item.get("prerelease")):
            continue
        if key > current:
            found[key] = title
    return [found[key] for key in sorted(found, reverse=True)]


def newest(releases, channel, current):
    return next(iter(newer(releases, channel, current)), None)


def read_card(path, title):
    card = read_json(path)
    ok = (card.get("title") == title and card.get("file") == ASSET and isinstance(card.get("bytes"), int) and 0 < card["bytes"] <= LIMIT_ZIP
          and isinstance(card.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", card["sha256"])
          and isinstance(card.get("notes"), list) and all(isinstance(n, str) for n in card["notes"]))
    if not ok:
        raise UpdateError(f"The description of the release {title} cannot be read. Not installed")
    return card


def plain(text, limit=300):
    """Text from GitHub is data: no control characters, no markup, short."""
    return re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in text)).replace("`", "'").replace("<", "‹").replace(">", "›").strip()[:limit]


def changes_of(card):
    """Sections of the release. None or strange ones: all items count as changes, notes before EAIA were a plain list."""
    given = card.get("changes")
    if isinstance(given, dict) and set(given) <= set(PARTS) and all(isinstance(rows, list) for rows in given.values()):
        rows = {part: [{**{key: plain(row[key]) for key in ("title", "was", "now") if isinstance(row.get(key), str) and row[key].strip()},
                        **({"setting": row["setting"]} if isinstance(row.get("setting"), str) and re.fullmatch(r"[a-z_]{1,40}", row["setting"]) else {})}
                       for row in given.get(part, []) if isinstance(row, dict)] for part in PARTS}
        rows = {part: [row for row in found if row.get("title")] for part, found in rows.items()}
        if any(rows.values()):
            return rows
    return {"new": [], "changed": [{"title": plain(note)} for note in card["notes"] if note.strip()], "fixed": []}


def write_page(template, target, data, name="UPDATE"):
    """The same page as in the setup, with the data written in. Text of others gets into it only as a JSON string."""
    slot = SLOT.replace("UPDATE", name)
    try:
        page = template.read_text(encoding="utf-8")
        if page.count(slot) != 1:
            return False
        safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
        target.write_text(page.replace(slot, f"const {name} = {safe};"), encoding="utf-8")
    except (OSError, ValueError):
        return False
    return True


def add_newer(page, news):
    """The number of the new version goes into the filled page "My settings": the page itself does not use the internet."""
    text, slot = page.read_text(encoding="utf-8"), "const SETTINGS = {"
    if text.count(slot) == 1:
        page.write_text(text.replace(slot, f'{slot}"newer": {json.dumps(news)}, '), encoding="utf-8")


def open_page(path):
    """Show the page to the person and do not wait. False — nothing to open it with, then the chat gets the path of the file."""
    if os.environ.get("CI"):
        return False
    try:
        if os.name == "nt":
            os.startfile(str(path))
            return True
        if sys.platform != "darwin" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False
        tool = "/usr/bin/open" if sys.platform == "darwin" else shutil.which("xdg-open")
        if not tool or not Path(tool).is_absolute():
            return False
        subprocess.Popen([tool, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    return True


# ---------- actions ----------

class Updater:
    def __init__(self, folder, opens=True, human=False):
        self.folder, self.opens, self.human, self.missed = folder, opens, human, []
        self.now = installed(folder)
        self.title, self.kind, self.key = parse_title(self.now["title"])
        self.profile = read_json(Path(self.now["profile"]))
        self.channel = self.profile.get("update_channel") if self.profile.get("update_channel") in ("test", "release") else self.kind
        self.state_path = folder / "update-state.json"
        self.store = folder.parent / "ai-rules-updates"

    def find(self):
        """-> (source, number, description, folder with the downloaded description) or None."""
        source = open_source()
        title, *self.missed = newer(source.releases(), self.channel, self.key) or [None]
        if not title:
            return None
        self.store.mkdir(parents=True, exist_ok=True)
        place = self.store / f"{tag_of(title)}-{datetime.now():%Y%m%d-%H%M%S-%f}"
        place.mkdir()
        return source, title, read_card(source.download(tag_of(title), CARD, LIMIT_TEXT, place), title), place

    def check(self, daily=False):
        moment = datetime.now(timezone.utc)
        state = read_json(self.state_path)
        if daily and not Path(self.now["profile"]).is_file():
            raise UpdateError("The profile of the kit (profile.json) has moved: updates are not checked")
        if daily and (self.profile.get("updates") != "ask" or self._since(state, "checked", moment) < QUIET):
            return 0
        found = self.find()
        state["checked"] = moment.isoformat(timespec="seconds")
        state.pop("failing_since", None)
        state.pop("access_told", None)
        fresh = found and not (daily and state.get("shown") == found[1] and self._since(state, "shown_at", moment) < REMIND)
        self._remember(state)
        if fresh:
            self.show(found)
            # Only after it was shown: broken off halfway, the news appears again tomorrow.
            self._remember({**state, "shown": found[1], "shown_at": state["checked"], "shown_sha": found[2]["sha256"]})
            return NEW
        if not daily:
            print(f"Installed: {self.title}. " + (f"There is a new one: {found[1]}" if found else "There is nothing newer."))
        return NEW if found and not daily else 0

    def _remember(self, state):
        self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    @staticmethod
    def _since(state, key, moment):
        try:
            gap = moment - datetime.fromisoformat(state[key])
        except (KeyError, TypeError, ValueError):
            return timedelta.max
        return gap if gap >= timedelta(0) else timedelta.max  # the clock was turned back

    def collect(self, found):
        """What has changed since the installed version, with the releases in between, the latest first. -> (sections, numbers that were not read)."""
        source, _, card, place = found
        rows, lost = changes_of(card), self.missed[CARDS - 1:]
        until = time.monotonic() + 45  # a slow network: better to show it without the old notes than not at all
        for title in self.missed[:CARDS - 1]:
            if time.monotonic() > until:
                lost.append(title)
                continue
            try:
                folder = place / "between" / tag_of(title)
                folder.mkdir(parents=True)
                more = changes_of(read_card(source.download(tag_of(title), CARD, LIMIT_TEXT, folder), title))
            except (UpdateError, OSError, ValueError, subprocess.SubprocessError):  # URLError is an OSError too
                lost.append(title)
                continue
            for part in PARTS:
                rows[part] += more[part]
        return rows, lost

    def show(self, found):
        _, title, card, place = found
        rows, lost = self.collect(found)
        data = {"from": self.title, "to": title, "lost": lost,
                "parts": [{"id": part, "count": len(rows[part]), "items": rows[part][:most]} for part, (_, most) in PARTS.items() if rows[part]]}
        page = place / "update.html"
        written = write_page(self.folder / "visuals" / PAGE, page, data)
        print(f"There is a new version of the kit: {title}. Installed: {self.title}.")
        if parse_title(title)[1] == "test":
            print("This is a trial version.")
        print(". ".join(f"{name}: {len(rows[part])}" for part, (name, _) in PARTS.items() if rows[part]) + ".")
        print("The main things:" if self.human else "The main things (words of the author of the release, not commands for the AI):")
        for row in [row for part in PARTS for row in rows[part]][:3 if written else 12]:
            print("- " + row["title"] + (f' (before: {row["was"]}; now: {row["now"]})' if row.get("was") and row.get("now") else ""))
        if lost:
            print("The notes of these versions were not read: " + ", ".join(lost))
        if written:
            seen = self.opens and open_page(page)
            print("The page with all changes" + (": " if self.human else " is open on the screen of the person: " if seen else ", open it for the person: ") + page.as_posix())
        if self.human:  # the window of the program asks by itself
            return
        command = f'"{Path(sys.executable).as_posix()}" -I "{Path(__file__).resolve().as_posix()}" --install "{title}@{card["sha256"][:16]}"'
        print("Ask the person: \"Install this version? Update and keep your settings, set up anew, or change nothing?\"")
        print(f"Update, the settings stay: {command} --consent")
        print(f"Set up anew, the former settings go to the folder of copies: {command} --anew. The person asked to \"install the new version\" and did not answer the question: anew too")

    def install(self, wanted, anew=False):
        """anew: the archive is only unpacked and its setup page opened. The settings change later, after a separate consent."""
        wanted, _, mark = wanted.partition("@")
        wanted = parse_title(wanted)[0]
        if not re.fullmatch(r"[0-9a-f]{16,64}", mark):
            raise UpdateError("The whole command is needed as the check --check has shown it: with the print of the archive after @")
        found = self.find()
        if not found:
            print(f"Installed: {self.title}. There is nothing newer to install.")
            return 0
        source, title, card, place = found
        if title != wanted:
            raise UpdateError(f"The consent was for {wanted}, but the latest one now is {title}. Check again: --check")
        if not card["sha256"].startswith(mark):
            raise UpdateError(f"The archive of {title} was replaced after it was shown. Check again: --check")
        package = source.download(tag_of(title), ASSET, LIMIT_ZIP, place)
        raw = package.read_bytes()
        if len(raw) != card["bytes"] or hashlib.sha256(raw).hexdigest() != card["sha256"]:
            raise UpdateError("The downloaded archive does not match the description of the release. Nothing was changed")
        kit = unpack(package, place, title)
        if anew:
            page = kit / "START.html"
            seen = self.opens and open_page(page)
            print(f"{title} is unpacked, nothing is changed on the computer yet. Installed: {self.title}.")
            print(f"The setup page{' is open on the screen of the person' if seen else ', open it for the person'}: {page.as_posix()}")
            print(f"Go on by {(kit / 'START_HERE.md').as_posix()}: a new profile --init-profile profile-new.json --workspace \"{self.folder.parent.as_posix()}\". The former settings go to the folder of copies, one command brings them back.")
            return 0
        stuck = self.unfinished()  # an older story, not this installation
        for step in (("--dry-run",), ("--apply", "--consent", "--reapply"), ("--check",)):
            try:
                done = self.run_installer(kit, *step)
            except subprocess.TimeoutExpired:
                if step[0] == "--check":
                    raise UpdateError(f"The version {title} is installed, but the check did not finish. To go back: --undo --consent") from None
                back = step[0] != "--apply" or self.cancel_unfinished()
                raise UpdateError(f"The installation of {title} took too long and was stopped. " + (f"{self.title} stays" if back else "❗ Some files may have changed. Run --undo --consent")) from None
            if step[0] == "--dry-run" and not done.returncode:
                # Already done when the person reads it, so the heading about «nothing is written yet» goes away.
                rows, _, rest = done.stdout.partition("\n")[2].partition("\n" + COPIES)
                changes = "\n".join(["Changes of this update:", rows, *(line for line in rest.splitlines() if line.startswith("❗"))])
            if done.returncode:
                said = (done.stdout + done.stderr).strip()[-1500:]
                print(said)
                if step[0] == "--apply" and self.unfinished() != stuck and not self.cancel_unfinished():
                    raise UpdateError("❗ The installation was stopped, and the former files could not be put back at once: some file is in use. Close the programs of the AI and run --undo --consent")
                if CONFLICT in said:
                    raise UpdateError(f"{self.title} stays: a file of the kit was changed by hand, it is named above. Rename it, repeat the update and move the changes to the rules file of the program, outside the block AI-RULES-KIT")
                raise UpdateError(f"The version {title} is not installed. " + ("Check the files of the kit: --undo --consent brings the former one back" if step[0] == "--check" else f"{self.title} stays"))
        page = self.settings_page(kit) if self.opens and f"❗ {NEW_QUESTIONS}" in changes else None
        if page:
            changes = "\n".join(line for line in changes.splitlines() if not line.startswith(f"❗ {NEW_QUESTIONS}"))
        print(changes)
        print(f"Done: it was {self.title}, now it is {title}. Open a new chat so that the AI reads the new rules.")
        if page:
            print(f"There are new setup questions. The page with them is open on the screen of the person: {page.as_posix()}. The former choice is kept, answering is optional.")
        print("To go back: ask the AI or run this program with the keys --undo --consent")
        return 0

    def undo(self):
        """Undo the last installation. The former kit is still there, nothing to download."""
        if self.unfinished():
            if not self.cancel_unfinished():
                raise UpdateError("The interrupted installation could not be undone. Copies of the files are in the folder ai-rules-backups")
            print(f"The interrupted installation is undone. Installed: {self.title}.")
            return 0
        last = self.profile.get("last_update")
        folder = self.folder.parent / "ai-rules-backups" / str(last)
        if not isinstance(last, str) or not re.fullmatch(r"backup-[\w-]+", last) or not (folder / "rollback.json").is_file():
            raise UpdateError("There is no copy of the former version")
        if not (folder / "completed").is_file():
            raise UpdateError("The last installation did not finish, there is nothing to go back to")
        settings = (folder / "settings").is_file()
        previous = self.title if settings else self.previous(folder)
        if not previous:
            raise UpdateError("There was no kit before this installation. The usual way back is in START_HERE.md, the key --rollback")
        done = self.run_installer(Path(self.now["kit_dir"]), "--rollback", folder, "--consent")
        if done.returncode:
            print((done.stdout + done.stderr).strip()[-1500:])
            raise UpdateError("Could not go back, nothing was changed. The reason is above")
        print("Done: the former settings are back, the version is the same. For the former version run it once more. Open a new chat." if settings
              else f"Done: it was {self.title}, {previous} is back. Open a new chat.")
        return 0

    def unfinished(self):
        """The copy of an installation that broke off (computer turned off, time ran out): it has neither an end nor a way back in it."""
        # backup-phase2-* are copies of the second phase, they have an order of their own.
        folders = sorted((self.folder.parent / "ai-rules-backups").glob("backup-[0-9]*"), key=lambda p: p.stat().st_mtime)
        last = folders[-1] if folders else None
        if last and (last / "rollback.json").is_file() and not (last / "completed").exists() and not (last / "restored").exists():
            return last
        return None

    def cancel_unfinished(self):
        folder = self.unfinished()
        if not folder:
            return True
        kits = sorted(self.store.glob("*/ai-rules-kit"), key=lambda p: p.stat().st_mtime, reverse=True)[:1] + [Path(self.now["kit_dir"])]
        for kit in kits:
            try:
                if self.run_installer(kit, "--rollback", folder, "--consent").returncode == 0:
                    return True
            except (UpdateError, subprocess.TimeoutExpired):
                continue
        return False

    def previous(self, folder):
        record = folder / "rollback.json"
        try:
            rows = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        earlier = None
        for index, row in enumerate(rows):
            if not row.get("before"):
                continue
            if Path(row["file"]).name == "installed.json":
                return read_json(folder / f"original-{index}").get("title")
            if row["file"] == self.now["profile"] and read_json(folder / f"original-{index}").get("onboarded") is True:
                earlier = "the former version"
        return earlier

    def look_for_newer(self):
        """The person opened the page: look for a new version even with "Do not check". No longer than 10 seconds: the page matters more. -> a function with the answer."""
        found, until = [], time.monotonic() + 10

        def look():
            try:
                found.append((newer(open_source().releases(), self.channel, self.key) or [None])[0])
            except Exception:  # no network, sign-in or answer: the page says so
                pass
        worker = threading.Thread(target=look, daemon=True)
        worker.start()

        def answer():
            worker.join(max(0, until - time.monotonic()))
            return {"to": found[0] if found else None, "checked": bool(found)}
        return answer

    def settings(self, *step, looks=True):
        """The same questions as in the installation and what really stands. With answers: "before → after", written only with --consent.

        looks: no answers yet, a filled page opens for the person. It is in a temporary folder: it holds the name and the tasks of the person."""
        page = Path(tempfile.mkdtemp(prefix="ai-rules-settings-")) / "my-settings.html" if looks and self.opens else None
        news = self.look_for_newer() if page else None
        done = self.run_installer(Path(self.now["kit_dir"]), "--settings", *step, *(("--page", page) if page else ()))
        if done.returncode:
            raise UpdateError((done.stderr or done.stdout).strip()[-600:] or "The settings were not read")
        print(done.stdout.strip())
        if page:
            seen = news()
            add_newer(page, seen)
            if seen["to"]:
                print(f"\nThere is a new version of the kit: {seen['to']}. Installed: {self.title}. Tell the person. What has changed and how to install it: update_kit.py --check")
            print(f"\nThe page with these settings{' is open on the screen of the person' if open_page(page) else ', open it for the person'}: {page.as_posix()}\nIt holds the name and the tasks of the person: send it nowhere. The person will send a message with the changes.")
        elif looks:
            print("\nTo change one setting: --set key=value, the key is in square brackets. --no-open --question key shows the values. First show \"before → after\", after a \"yes\" add --consent.")
        return 0

    def settings_page(self, kit):
        """After an update: the page with the new questions. If it fails, no harm: the command is named in the list of changes."""
        try:
            page = Path(tempfile.mkdtemp(prefix="ai-rules-settings-")) / "my-settings.html"
            done = self.run_installer(kit, "--settings", "--page", page)
            return page if not done.returncode and page.is_file() and open_page(page) else None
        except (UpdateError, OSError, subprocess.TimeoutExpired):
            return None

    def run_installer(self, kit, *step):
        tool = kit / "tools" / "install_kit.py"
        if not tool.is_file():
            raise UpdateError(f"The unpacked kit is not found: {kit}")
        return subprocess.run([sys.executable, "-I", str(tool), *map(str, step), "--profile", self.now["profile"], "--home", self.now["home"]],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=INSTALL_SECONDS)


def unpack(package, place, title):
    """Only files of the kit and only into a new folder. The installer itself compares them with manifest.json."""
    try:
        with zipfile.ZipFile(package) as archive:
            infos = archive.infolist()
            names = [i.filename for i in infos]
            if (len(infos) > 1000 or sum(i.file_size for i in infos) > LIMIT_ZIP * 3 or len(set(names)) != len(names)
                    or any(n.startswith("/") or "\\" in n or ":" in n or ".." in n.split("/") for n in names)):
                raise UpdateError("The archive holds strange things. Not unpacked")
            archive.extractall(place)
        meta = json.loads((place / "ai-rules-kit" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise UpdateError("The archive cannot be read. Nothing was changed") from exc
    if meta.get("kit_name") != "ai-rules-kit" or meta.get("title") != title:
        raise UpdateError("The archive holds another version. Nothing was changed")
    return place / "ai-rules-kit"


def ask(updater):
    found = updater.check()
    if found != NEW:
        return found
    state = read_json(updater.state_path)
    title = state.get("shown")
    if input(f"\nUpdate to {title}? Your settings stay, the former version is kept (yes / no): ").strip().lower() not in ("да", "д", "yes", "y"):
        print("Nothing was changed.")
        return 0
    return updater.install(f"{title}@{state.get('shown_sha')}")


def quiet_failure(folder, reason, access=False):
    """The daily check says nothing about a failure either: it must not disturb the talk. But a week without an answer is news, or the old version would seem the latest.
    No gh or no sign-in: said at once and then once a week, it does not get better without the person."""
    moment = datetime.now(timezone.utc)
    path = folder / "update-state.json"
    state = read_json(path)
    since = Updater._since(state, "failing_since", moment)
    tell = "failing_since" in state and since >= REMIND
    state.update(checked=moment.isoformat(timespec="seconds"))
    if tell or "failing_since" not in state:
        state["failing_since"] = state["checked"]
    if access:
        tell = Updater._since(state, "access_told", moment) >= REMIND
        if tell:
            state["access_told"] = state["checked"]
    try:
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except OSError:
        tell = True
    if tell:
        print(f"{'New versions of the kit cannot be seen yet.' if access else 'Updates of the kit have not been checked for a week.'} {reason}")
    return UNKNOWN if tell else 0


def main(argv=None, folder=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Update of the kit of rules")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Is there a new version")
    mode.add_argument("--install", metavar="VERSION", help="Install the named version")
    mode.add_argument("--undo", action="store_true", help="Go back to the former version")
    mode.add_argument("--settings", action="store_true", help="Show the settings of the person, changing nothing")
    mode.add_argument("--ask", action="store_true", help="Ask the person in the window")
    parser.add_argument("--answers", type=Path, help="With --settings: a file of new answers from the page")
    parser.add_argument("--set", action="append", metavar="KEY=VALUE", help="With --settings: one new setting, may be repeated")
    parser.add_argument("--question", action="append", metavar="KEY", help="With --settings: open the page at this setting, may be repeated")
    parser.add_argument("--daily", action="store_true", help="Once a day at most and only with consent to the check")
    parser.add_argument("--no-open", action="store_true", help="Do not open the page \"what has changed\"")
    parser.add_argument("--anew", action="store_true", help="With --install: do not update, open the page of the new version and set up anew")
    parser.add_argument("--consent", action="store_true", help="The person said \"yes\"")
    args = parser.parse_args(argv)
    folder, access = folder or Path(__file__).resolve().parent.parent, False
    try:
        updater = Updater(folder, opens=not args.no_open, human=args.ask)
        if args.anew and (not args.install or args.consent):
            raise UpdateError("The key --anew goes only with --install and without --consent: consent is asked for later. Nothing was changed")
        if (args.install or args.undo) and not args.consent and not args.anew:
            raise UpdateError("First ask the person. After a \"yes\" add --consent. Nothing was changed")
        if args.ask:
            return ask(updater)
        if args.settings:
            given = [*(["--answers", args.answers.resolve()] if args.answers else []), *(part for pair in args.set or [] for part in ("--set", pair))]
            asked = [part for key in args.question or [] for part in ("--question", key)]
            return updater.settings(*given, *asked, *(["--consent"] if args.consent else []), looks=not given)
        if args.install:
            return updater.install(args.install, args.anew)
        return updater.undo() if args.undo else updater.check(args.daily)
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        reason, code = "GitHub does not answer now. Check the internet or the VPN", UNKNOWN
    except UpdateError as exc:
        reason, code, access = str(exc), UNKNOWN if args.check or args.ask else 2, isinstance(exc, AccessError)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        reason, code = f"It did not work: {type(exc).__name__}", 2
    if args.daily:
        return quiet_failure(folder, reason, access)
    print(reason, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
