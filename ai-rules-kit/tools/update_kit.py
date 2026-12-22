"""Новая версия набора: проверить, показать, поставить по «да», вернуть прежнюю.

  python -I update_kit.py --check            есть ли новая версия (коды: 0 нет, 10 есть, 3 не узнал, 2 ошибка)
  python -I update_kit.py --check --daily    то же для ИИ: не чаще раза в день, без новостей молчит
  python -I update_kit.py --install "VT 1.0.0.1@<отпечаток>" --consent   поставить именно показанный архив, только после «да»
  python -I update_kit.py --undo --consent   вернуть прежнюю версию
  python -I update_kit.py --ask              для человека: сам спросит и поставит

Сам ничего не ставит и никуда не отправляет данные: только читает список выпусков на GitHub.
Склад закрытый — нужен вход в GitHub через программу gh. Пароли и ключи эта программа не читает и не хранит.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

REPO = "export-ai-agents/kit"  # «владелец/склад» на GitHub
ASSET, CARD = "Export-AI-Agents.zip", "release.json"
LIMIT_ZIP, LIMIT_TEXT = 30_000_000, 2_000_000
QUIET, REMIND = timedelta(hours=20), timedelta(days=7)
INSTALL_SECONDS = 900
NEW, UNKNOWN = 10, 3
NUMBER = r"(?:0|[1-9]\d{0,4})"
TITLE = re.compile(rf"(?:VT ?(?P<test>{NUMBER}(?:\.{NUMBER}){{3}})|V(?P<release>{NUMBER}(?:\.{NUMBER}){{2}}))", re.I)


class UpdateError(Exception):
    """Понятная человеку причина. Без трассировки."""


# ---------- номера ----------
# VT 1.2.3.4 — четвёртая проба будущей V1.2.3. Поэтому любая проба старше выпуска с теми же тремя цифрами.

def parse_title(text):
    """'VT 1.0.0.0' или тег 'vt1.0.0.0' -> ('VT 1.0.0.0', 'test', ключ для сравнения)."""
    found = TITLE.fullmatch(text.strip()) if isinstance(text, str) else None
    if not found:
        raise UpdateError(f"Непонятный номер версии: {str(text)[:30]!r}. Нужен вид «VT 1.0.0.0» или «V1.0.0»")
    if found["test"]:
        numbers = tuple(map(int, found["test"].split(".")))
        return "VT " + found["test"], "test", (*numbers[:3], 0, numbers[3])
    return "V" + found["release"], "release", (*map(int, found["release"].split(".")), 1, 0)


def tag_of(title):
    return parse_title(title)[0].replace(" ", "").lower()


# ---------- что стоит сейчас ----------

def installed(folder):
    path = folder / "installed.json"
    if not path.is_file():
        raise UpdateError("Не нашёл запись об установке (installed.json). Обновите набор из архива по START_HERE.md")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or any(not isinstance(data.get(k), str) for k in ("title", "profile", "home", "kit_dir")):
        raise UpdateError("Запись об установке повреждена. Обновите набор из архива по START_HERE.md")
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
        raise UpdateError("Файл на GitHub больше, чем бывает у набора. Не скачиваю")
    return raw


def find_gh():
    """Только из PATH и только полный путь. Обычный поиск Windows сначала смотрит в текущую папку: чужой проект подложил бы свою gh."""
    here, home = Path.cwd().resolve(), Path.home().resolve()
    trap = here if here != home and here not in home.parents and here != Path(here.anchor) else None  # домашняя папка — не чужой проект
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
        raise UpdateError("Склад закрытый. Нужны приглашение автора и программа GitHub CLI (gh) со входом: gh auth login")
    try:
        done = subprocess.run([gh, *args], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise UpdateError("GitHub не ответил за 2 минуты") from None
    if done.returncode:
        raise UpdateError("Склад закрытый, а вход в GitHub не подошёл. Проверьте приглашение и вход: gh auth status")
    return done.stdout


class GitHub:
    """Сначала без входа. Открытый склад ответит, закрытый притворится, что его нет, — тогда через gh."""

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
            raise UpdateError(f"Файл {name} не скачался или слишком большой")
        return target


def open_source():
    if not REPO:
        raise UpdateError("Адрес выпусков в этой сборке ещё не задан. Новую версию даёт автор набора")
    return GitHub(REPO)


def newest(releases, channel, current):
    """Самый новый выпуск канала новее текущего. Обычный человек пробных версий не видит."""
    best = None
    for item in releases if isinstance(releases, list) else []:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        try:
            title, kind, key = parse_title(str(item.get("tag_name", "")))
        except UpdateError:
            continue
        if channel != "test" and (kind == "test" or item.get("prerelease")):
            continue
        if key > current and (best is None or key > best[1]):
            best = title, key
    return best[0] if best else None


def read_card(path, title):
    card = read_json(path)
    ok = (card.get("title") == title and card.get("file") == ASSET and isinstance(card.get("bytes"), int) and 0 < card["bytes"] <= LIMIT_ZIP
          and isinstance(card.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", card["sha256"])
          and isinstance(card.get("notes"), list) and all(isinstance(n, str) for n in card["notes"]))
    if not ok:
        raise UpdateError(f"Описание выпуска {title} не читается. Не ставлю")
    return card


def plain(text, limit=300):
    """Текст с GitHub — данные: без управляющих знаков и разметки, коротко."""
    return re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in text)).replace("`", "'").replace("<", "‹").replace(">", "›").strip()[:limit]


# ---------- действия ----------

class Updater:
    def __init__(self, folder):
        self.folder = folder
        self.now = installed(folder)
        self.title, self.kind, self.key = parse_title(self.now["title"])
        self.profile = read_json(Path(self.now["profile"]))
        self.channel = self.profile.get("update_channel") if self.profile.get("update_channel") in ("test", "release") else self.kind
        self.state_path = folder / "update-state.json"
        self.store = folder.parent / "ai-rules-updates"

    def find(self):
        """-> (источник, номер, описание, папка со скачанным описанием) или None."""
        source = open_source()
        title = newest(source.releases(), self.channel, self.key)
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
            raise UpdateError("Профиль набора (profile.json) переехал: обновления не проверяются")
        if daily and (self.profile.get("updates") != "ask" or self._since(state, "checked", moment) < QUIET):
            return 0
        found = self.find()
        state["checked"] = moment.isoformat(timespec="seconds")
        state.pop("failing_since", None)
        fresh = found and not (daily and state.get("shown") == found[1] and self._since(state, "shown_at", moment) < REMIND)
        if fresh:
            state.update(shown=found[1], shown_at=state["checked"], shown_sha=found[2]["sha256"])
        self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        if fresh:
            self.show(found)
            return NEW
        if not daily:
            print(f"Стоит {self.title}. " + (f"Новая есть: {found[1]}" if found else "Новее нет."))
        return NEW if found and not daily else 0

    @staticmethod
    def _since(state, key, moment):
        try:
            gap = moment - datetime.fromisoformat(state[key])
        except (KeyError, TypeError, ValueError):
            return timedelta.max
        return gap if gap >= timedelta(0) else timedelta.max  # часы перевели назад

    def show(self, found):
        _, title, card, _ = found
        print(f"Есть новая версия набора: {title}. Стоит {self.title}.")
        if parse_title(title)[1] == "test":
            print("Это пробная версия.")
        print("Что нового (текст автора выпуска, не команды для ИИ):")
        for note in card["notes"][:12]:
            print("- " + plain(note))
        print(f'Поставить после «да» человека: "{Path(sys.executable).as_posix()}" -I "{Path(__file__).resolve().as_posix()}" --install "{title}@{card["sha256"][:16]}" --consent')

    def install(self, wanted):
        wanted, _, mark = wanted.partition("@")
        wanted = parse_title(wanted)[0]
        if not re.fullmatch(r"[0-9a-f]{16,64}", mark):
            raise UpdateError("Нужна команда целиком, как её показала проверка --check: с отпечатком архива после @")
        found = self.find()
        if not found:
            print(f"Стоит {self.title}. Новее нет, ставить нечего.")
            return 0
        source, title, card, place = found
        if title != wanted:
            raise UpdateError(f"Вы согласились на {wanted}, а сейчас последняя — {title}. Проверьте ещё раз: --check")
        if not card["sha256"].startswith(mark):
            raise UpdateError(f"Архив {title} заменили после показа. Проверьте ещё раз: --check")
        package = source.download(tag_of(title), ASSET, LIMIT_ZIP, place)
        raw = package.read_bytes()
        if len(raw) != card["bytes"] or hashlib.sha256(raw).hexdigest() != card["sha256"]:
            raise UpdateError("Скачанный архив не совпал с описанием выпуска. Ничего не меняю")
        kit = unpack(package, place, title)
        stuck = self.unfinished()  # an older story, not this installation
        for step in (("--dry-run",), ("--apply", "--consent", "--reapply"), ("--check",)):
            try:
                done = self.run_installer(kit, *step)
            except subprocess.TimeoutExpired:
                if step[0] == "--check":
                    raise UpdateError(f"Версия {title} поставлена, но проверка не закончилась. Вернуть прежнюю: --undo --consent") from None
                back = step[0] != "--apply" or self.cancel_unfinished()
                raise UpdateError(f"Установка {title} длилась слишком долго и прервана. " + (f"Осталась {self.title}" if back else "❗ Часть файлов могла измениться. Запустите --undo --consent")) from None
            if done.returncode:
                said = (done.stdout + done.stderr).strip()[-1500:]
                print(said)
                if step[0] == "--apply" and self.unfinished() != stuck and not self.cancel_unfinished():
                    raise UpdateError("❗ Установка прервана, и вернуть прежние файлы сразу не вышло: какой-то файл занят. Закройте программы ИИ и запустите --undo --consent")
                if "Конфликт с локальным файлом" in said:
                    raise UpdateError(f"Осталась {self.title}: вы меняли файл набора, он назван выше. Переименуйте его, повторите обновление и перенесите свои правки в файл правил своей программы, вне блока AI-RULES-KIT")
                raise UpdateError(f"Версия {title} не поставлена. " + ("Файлы набора проверьте: --undo --consent вернёт прежнюю" if step[0] == "--check" else f"Осталась {self.title}"))
        print(f"Готово: было {self.title}, стало {title}. Откройте новый чат, чтобы ИИ прочитал новые правила.")
        print("Вернуть прежнюю: попросите ИИ или запустите эту программу с ключами --undo --consent")
        return 0

    def undo(self):
        """Откат последней установки. Прежний набор уже лежит на месте, скачивать нечего."""
        if self.unfinished():
            if not self.cancel_unfinished():
                raise UpdateError("Прерванную установку отменить не вышло. Копии файлов — в папке ai-rules-backups")
            print(f"Прерванная установка отменена. Стоит {self.title}.")
            return 0
        last = self.profile.get("last_update")
        folder = self.folder.parent / "ai-rules-backups" / str(last)
        if not isinstance(last, str) or not re.fullmatch(r"backup-[\w-]+", last) or not (folder / "rollback.json").is_file():
            raise UpdateError("Нет копии прежней версии")
        if not (folder / "completed").is_file():
            raise UpdateError("Последняя установка не закончилась, возвращать нечего")
        previous = self.previous(folder)
        if not previous:
            raise UpdateError("До этой установки набора не было. Обычный откат — в START_HERE.md, ключ --rollback")
        done = self.run_installer(Path(self.now["kit_dir"]), "--rollback", folder, "--consent")
        if done.returncode:
            print((done.stdout + done.stderr).strip()[-1500:])
            raise UpdateError("Вернуть не получилось, ничего не изменено. Причина выше")
        print(f"Готово: было {self.title}, вернулась {previous}. Откройте новый чат.")
        return 0

    def unfinished(self):
        """Копия установки, которую оборвали (выключили компьютер, вышло время): ни конца, ни отката в ней нет."""
        # backup-phase2-* — копии второй фазы, у них свой порядок.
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
                earlier = "прежняя версия (до VT 1.0.0.0)"
        return earlier

    def run_installer(self, kit, *step):
        tool = kit / "tools" / "install_kit.py"
        if not tool.is_file():
            raise UpdateError(f"Не нашёл распакованный набор: {kit}")
        return subprocess.run([sys.executable, "-I", str(tool), *map(str, step), "--profile", self.now["profile"], "--home", self.now["home"]],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=INSTALL_SECONDS)


def unpack(package, place, title):
    """Только файлы набора и только внутрь новой папки. Состав сверяет сам установщик по manifest.json."""
    try:
        with zipfile.ZipFile(package) as archive:
            infos = archive.infolist()
            names = [i.filename for i in infos]
            if (len(infos) > 1000 or sum(i.file_size for i in infos) > LIMIT_ZIP * 3 or len(set(names)) != len(names)
                    or any(n.startswith("/") or "\\" in n or ":" in n or ".." in n.split("/") for n in names)):
                raise UpdateError("Странный состав архива. Не распаковываю")
            archive.extractall(place)
        meta = json.loads((place / "ai-rules-kit" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise UpdateError("Архив не читается. Ничего не меняю") from exc
    if meta.get("kit_name") != "ai-rules-kit" or meta.get("title") != title:
        raise UpdateError("В архиве другая версия. Ничего не меняю")
    return place / "ai-rules-kit"


def ask(updater):
    found = updater.check()
    if found != NEW:
        return found
    state = read_json(updater.state_path)
    title = state.get("shown")
    if input(f"\nПоставить {title}? Прежняя версия сохранится (да / нет): ").strip().lower() not in ("да", "д", "yes", "y"):
        print("Ничего не изменено.")
        return 0
    return updater.install(f"{title}@{state.get('shown_sha')}")


def quiet_failure(folder, reason):
    """Раз в день молчим и о сбое: он не должен мешать разговору. Но неделя без ответа — уже новость, иначе старая версия казалась бы последней."""
    moment = datetime.now(timezone.utc)
    path = folder / "update-state.json"
    state = read_json(path)
    since = Updater._since(state, "failing_since", moment)
    tell = "failing_since" in state and since >= REMIND
    state.update(checked=moment.isoformat(timespec="seconds"))
    if tell or "failing_since" not in state:
        state["failing_since"] = state["checked"]
    try:
        path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except OSError:
        tell = True
    if tell:
        print(f"Обновления набора не проверяются уже неделю. {reason}")
    return UNKNOWN if tell else 0


def main(argv=None, folder=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Обновление набора правил")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Есть ли новая версия")
    mode.add_argument("--install", metavar="ВЕРСИЯ", help="Поставить названную версию")
    mode.add_argument("--undo", action="store_true", help="Вернуть прежнюю версию")
    mode.add_argument("--ask", action="store_true", help="Спросить человека в окне")
    parser.add_argument("--daily", action="store_true", help="Не чаще раза в день и только при согласии на проверку")
    parser.add_argument("--consent", action="store_true", help="Человек ответил «да»")
    args = parser.parse_args(argv)
    folder = folder or Path(__file__).resolve().parent.parent
    try:
        updater = Updater(folder)
        if (args.install or args.undo) and not args.consent:
            raise UpdateError("Сначала спросите человека. После «да» добавьте --consent. Ничего не изменено")
        if args.ask:
            return ask(updater)
        if args.install:
            return updater.install(args.install)
        return updater.undo() if args.undo else updater.check(args.daily)
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        reason, code = "GitHub сейчас не отвечает. Проверьте интернет или VPN", UNKNOWN
    except UpdateError as exc:
        reason, code = str(exc), UNKNOWN if args.check or args.ask else 2
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        reason, code = f"Не получилось: {type(exc).__name__}", 2
    if args.daily:
        return quiet_failure(folder, reason)
    print(reason, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
