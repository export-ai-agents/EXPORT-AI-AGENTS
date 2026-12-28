"""Точки возврата через Git: сохранить проект целиком перед крупной правкой и вернуть, как было.

  python -I git_point.py save "<перед чем>" --repo "<папка>"          сохранить точку
  python -I git_point.py list --repo "<папка>"                        какие точки есть
  python -I git_point.py diff <точка> --repo "<папка>"                что изменилось после неё
  python -I git_point.py back <точка> [--file "<путь>"] --consent --repo "<папка>"   вернуть файлы, только после «да»
  python -I git_point.py start --consent --repo "<папка>"             включить Git в папке, только после «да»

Коды: 0 — сделано, 1 — нельзя или не вышло, 3 — на компьютере нет Git.
Точка видит и несохранённые в Git, и новые файлы. Ветку, коммиты и подготовленное к коммиту не меняет, в интернет ничего не отправляет.
Возврат сначала сохраняет, как есть сейчас. Файлы, которых в точке не было, остаются на месте.
На месте возврата лежит то, что сохранить нельзя (файл из .gitignore, ключ) — возврат отказывает и ничего не меняет.
--repo — папка, где включён Git, а не папка внутри неё.
Файлы с ключами (.env, *.pem и подобные) в точки не попадают и при возврате не меняются.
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

REFS = "refs/kit-points/"  # не ветки и не метки: обычный push их не отправляет
SECRET = (".env", ".env.*", "*.env", ".envrc", ".npmrc", ".pypirc", ".netrc", "_netrc", ".git-credentials", "*.pem", "*.key", "*.pfx", "*.p12", "*.ppk", "*.jks", "*.keystore", "*.kdbx",
          "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", "credentials*.json", "client_secret*.json", "service-account*.json", "service_account*.json", "auth.json", "token.json", "tokens.json",
          "secrets.json", "secrets.toml", "secrets.yaml", "secrets.yml")
SAMPLE = (".env.example", ".env.sample", ".env.template", ".env.dist")  # образцы без ключей
LIMIT = 500_000_000  # новые файлы тяжелее этого в точку не кладём молча
IGNORE = "# Ключи и пароли\n" + "\n".join(SECRET) + "\n" + "\n".join("!" + name for name in SAMPLE) + "\n\n# Временное\n__pycache__/\nnode_modules/\n.venv/\n*.tmp\n.DS_Store\nThumbs.db\n"
WAIT = 300  # секунд на одну команду Git
SITE = "https://git-scm.com/downloads"


class Refused(Exception):
    """Понятная человеку причина."""


class NoGit(Refused):
    pass


def find_git():
    """Только полный путь из PATH: программу из текущей папки не берём."""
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
    raise NoGit(f"На компьютере нет Git. Официальная страница: {SITE}. В Windows: winget install --id Git.Git -e --source winget. Ставь только после «да»")


def is_sample(name):
    return name.rsplit("/", 1)[-1].lower() in SAMPLE


def is_secret(name):
    return not is_sample(name) and any(fnmatch(name.rsplit("/", 1)[-1].lower(), mask) for mask in SECRET)


def under(name, folders):
    return any(name == folder or name.startswith(folder + "/") for folder in folders)


def is_junction(path):
    """Ссылка Windows на другую папку. Для Python до 3.12 она выглядит обычной папкой."""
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
            raise Refused(f"Нет такой папки: {folder}")
        found = self.run("rev-parse", "--show-toplevel", check=False)
        self.ready = found.returncode == 0
        if self.ready:
            self.top = Path(found.stdout.decode("utf-8", "surrogateescape").strip()).resolve()
        elif b"not a git repository" not in found.stderr:
            raise Refused("Git: " + found.stderr.decode("utf-8", "replace").strip()[:400])
        if self.top == Path.home().resolve() or self.top == Path(self.top.anchor):
            raise Refused(f"{self.top} — слишком большая папка для точек. Укажи папку проекта")
        if self.ready and not os.path.samefile(self.top, folder):
            raise Refused(f"Git включён не здесь, а в папке выше: {self.top}. Точка сохранит и вернёт её целиком. Спроси человека; согласен — повтори с --repo \"{self.top}\"")

    def run(self, *args, index=None, data=None, attributes=None, check=True):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(LC_ALL="C", GIT_AUTHOR_NAME="AI rules kit", GIT_AUTHOR_EMAIL="kit@localhost", GIT_COMMITTER_NAME="AI rules kit", GIT_COMMITTER_EMAIL="kit@localhost")
        if index:
            env["GIT_INDEX_FILE"] = str(index)
        if attributes:
            env["GIT_ATTR_SOURCE"] = attributes
        # Байты как есть: без замены концов строк, без чужих программ из настроек папки.
        try:
            done = subprocess.run([self.git, "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
                                   "-c", "core.hooksPath=" + os.devnull, "-c", "core.attributesFile=" + os.devnull, "-C", str(self.top), *args],
                                  input=data if data is not None else b"", capture_output=True, env=env, timeout=None if args[0] == "checkout-index" else WAIT)
        except subprocess.TimeoutExpired:
            raise Refused(f"Git не ответил за {WAIT // 60} мин: папка слишком большая. Файлы не изменены") from None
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
            raise Refused(f"В папке {self.top} Git ещё не включён. Объясни человеку зачем и после «да»: start --consent")

    def plain_bytes(self):
        """Git старше 2.41 не умеет не замечать .gitattributes и поменял бы концы строк."""
        version = re.search(r"(\d+)\.(\d+)", self.text("version"))
        if version and (int(version[1]), int(version[2])) < (2, 41) and self.run("ls-files", "-c", "-o", "--exclude-standard", "-z", "--", ":(glob)**/.gitattributes").stdout:
            raise Refused(f"Git {version[0]} старый, а в проекте есть .gitattributes: файлы вернулись бы изменёнными. Нужен Git 2.41 или новее: {SITE}")

    def tree(self, place):
        """Снимок папки в отдельном списке файлов: настоящий список Git не трогаем. -> (снимок, что не вошло)."""
        self.plain_bytes()
        if self.text("config", "--type=bool", "core.sparseCheckout", check=False) == "true":
            raise Refused("В проекте включён sparse-checkout: Git видит не все файлы, точка вышла бы неполной")
        new = names_of(self.run("ls-files", "-o", "--exclude-standard", "-z").stdout)
        own = [name.rstrip("/") for name in new if name.endswith("/")]  # папки со своим Git
        sizes = sorted(((path.stat().st_size, name) for name in new if not is_secret(name) for path in [self.top / name] if path.is_file()), reverse=True)
        if sum(size for size, _ in sizes) > LIMIT:
            raise Refused("Новые файлы слишком тяжёлые для точки: " + ", ".join(f"{name} ({size // 1_000_000} МБ)" for size, name in sizes[:3]) + ". Спроси человека: добавить их в .gitignore?")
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
            raise Refused(f"Нет точки {name[:40]!r}. Список — команда list")
        return REFS + name

    def save(self, what, place):
        tree, secret, nested = self.tree(place)
        what = " ".join(what.split())[:200]
        if not what:
            raise Refused("Напиши, перед чем точка")
        head = self.head()
        commit = self.text("commit-tree", tree, *(["-p", head] if head else []), "-m", what)
        stamp = name = f"{datetime.now():%Y%m%d-%H%M%S}"
        number, known = 2, dict(self.points())
        while name in known:
            name, number = f"{stamp}-{number}", number + 1
        self.run("update-ref", REFS + name, commit, "0" * len(commit))
        return name, tree, secret, nested

    def files(self, tree):
        """Что лежит в снимке: имя -> отпечаток содержимого."""
        return {name: row.split()[2] for row, _, name in (line.partition("\t") for line in names_of(self.run("ls-tree", "-r", "-z", tree).stdout))}

    def kept(self, path, saved, mark=""):
        """Лежит ли это в точке таким, как на диске. Содержимое сверяем само: Git мог файл пропустить или сохранить изменённым."""
        name = path.relative_to(self.top).as_posix()
        if path.is_symlink():
            return name in saved
        if is_junction(path) or not path.is_file():
            return False
        data = path.read_bytes()
        prints = {make(b"blob %d\0" % len(data) + data).hexdigest() for make in (hashlib.sha1, hashlib.sha256)}
        if mark in prints or saved.get(name) in prints:
            return True
        # Тот же файл, в имени поменялись большие и малые буквы.
        return any(other.casefold() == name.casefold() and saved[other] in prints and os.path.lexists(self.top / other) and os.path.samefile(self.top / other, path) for other in saved)

    def unsaved(self, name, mark, saved):
        """Что пропадёт, если записать файл name: лежит на его месте, а в точку не вошло."""
        path = self.top / name
        shown = lambda item: item.relative_to(self.top).as_posix()
        for folder in reversed(list(path.relative_to(self.top).parents)[:-1]):
            above = self.top / folder
            if is_junction(above):
                return [shown(above)]  # ссылка на чужую папку: запись ушла бы туда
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
        print("Файлы с ключами в точку не вошли: " + ", ".join(secret[:5]))
    if nested:
        print("Вложенные папки со своим Git и подмодули не вошли, им нужны свои точки или копии: " + ", ".join(nested[:5]))


def start(repo, consent):
    if repo.ready:
        print(f"Git здесь уже включён: {repo.top}")
        return
    if not consent:
        raise Refused("Нужно «да» человека: ключ --consent")
    repo.run("init", "-q")
    ignore = repo.top / ".gitignore"
    if not ignore.exists():
        ignore.write_text(IGNORE, encoding="utf-8")
    print(f"Git включён в папке {repo.top}. Всё хранится только на этом компьютере.")


def back(repo, name, only, consent, place):
    ref = repo.point(name)
    if not consent:
        raise Refused("Возврат меняет файлы, нужно «да» человека: ключ --consent. Сначала покажи ему diff")
    want, there = None, repo.files(ref)
    if only is not None:
        if not only.strip():
            raise Refused("Пустой --file. Нужен путь к файлу или папке проекта")
        path = Path(os.path.abspath(repo.top / only))
        try:
            want = path.relative_to(repo.top).as_posix()
        except ValueError:
            raise Refused("Файл не из этого проекта") from None
    fits = lambda item: want in (None, ".") or under(item, [want])
    if want and not any(map(fits, there)):
        raise Refused(f"В точке {name} нет такого пути: {want}. Большие и малые буквы должны совпадать")
    safe, now, secret, nested = repo.save(f"перед возвратом к {name}", place)
    print(f"Как было сейчас — сохранено: точка {safe}.")
    names = [item for item in repo.between(now, ref, "AMT") if fits(item) and not is_secret(item) and not under(item, nested)]
    saved = repo.files(now)
    lost = sorted({thing for item in names for thing in repo.unsaved(item, there[item], saved)})
    if lost:
        raise Refused(f"Возврат стёр бы то, чего нет ни в одной точке ({len(lost)}): " + ", ".join(lost[:5]) + ". Файлы не изменены. Спроси человека: переименовать их и повторить или вернуть остальное по одному через --file")
    if names:
        index = Path(place) / "back"
        repo.run("read-tree", ref, index=index)
        repo.run("checkout-index", "-f", "-z", "--stdin", index=index, attributes=repo.empty, data=b"".join(os.fsencode(item) + b"\0" for item in names))
    gone = [item for item in repo.between(now, ref, "D") if fits(item)]
    extra = [item for item in gone if os.path.lexists(repo.top / item) and ((repo.top / item).is_symlink() or not (repo.top / item).is_dir())]
    replaced = [item for item in gone if item not in extra and not under(item, nested)]
    print(f"Возвращено файлов: {len(names)}." if names else "Возвращать нечего: файлы такие же.")
    if extra:
        print(f"Появились после точки и остались на месте ({len(extra)}): " + ", ".join(extra[:5]))
    if replaced:  # папка стояла на месте файла или наоборот
        print(f"Уступили место файлам из точки, их копия — в точке {safe} ({len(replaced)}): " + ", ".join(replaced[:5]))
    tell(secret, nested)
    print(f"Передумали: back {safe}")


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
                print(f"Точка {name} сохранена: {repo.top}")
                tell(secret, nested)
            elif args.command == "list":
                print("\n".join(f"{name}  {what}" for name, what in repo.points()) or "Точек пока нет")
            elif args.command == "diff":
                ref = repo.point(args.point)
                print(repo.text("diff", "--stat", "--no-renames", ref, repo.tree(place)[0]) or "Ничего не изменилось")
            else:
                back(repo, args.point, args.file, args.consent, place)
    except NoGit as exc:
        print(exc, file=sys.stderr)
        return 3
    except (Refused, OSError) as exc:
        print(f"Не сделано: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
