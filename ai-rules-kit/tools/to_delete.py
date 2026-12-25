"""Вместо удаления: перенести ненужное в папку «на удаление» и записать, что и откуда. Очищает папку только человек.

  python -I to_delete.py "<путь>" ["<путь>" …] --why "<причина>"   перенести
  python -I to_delete.py --back "<имя в папке>"                    вернуть на прежнее место
  python -I to_delete.py --list                                    что лежит в папке

Коды: 0 — сделано, 1 — нельзя или не вышло. Чужое не перезаписывает, сама ничего не стирает.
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
HEAD = "# На удаление\n\nИИ сюда только переносит. Очищает папку человек.\n\n| Дата | Что | Откуда | Причина |\n|---|---|---|---|\n"


class Refused(Exception):
    """Понятная человеку причина."""


def full(value):
    """Полный путь. Последняя ссылка не раскрывается: переносим её саму, а не то, на что она указывает."""
    path = Path(os.path.abspath(os.path.expanduser(str(value))))
    return path.parent.resolve() / path.name


def inside(path, folder):
    return path == folder or folder in path.parents


def check(path):
    if not os.path.lexists(path):
        raise Refused(f"Нет такого файла или папки: {path}")
    box = BOX.resolve()
    if inside(path, box):
        raise Refused(f"Уже лежит в папке «на удаление»: {path}. Удаляет только человек")
    keep = [box, LOG.resolve(), Path.home().resolve(), WORKSPACE.resolve(), Path(__file__).resolve()]
    keep += [Path(os.environ[name]).resolve() for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(name)]
    if path == Path(path.anchor) or any(inside(place, path) for place in keep):
        raise Refused(f"Эту папку переносить нельзя, в ней нужное: {path}")
    system = [Path(os.environ[name]).resolve() for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)") if os.environ.get(name)]
    if os.name != "nt":
        system = [Path(p) for p in ("/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/System", "/Library", "/Applications")]
    if any(inside(path, place) or inside(path, place.resolve()) for place in system):  # в macOS /etc — ссылка на /private/etc
        raise Refused(f"Это системный файл: {path}")
    if any(c in str(path) for c in "|\n\r`"):
        raise Refused(f"В имени есть знак, который испортит журнал: {path!s}")


def free(name):
    """Свободное имя в папке: прежние файлы не трогаем."""
    path, number = BOX / name, 2
    while os.path.lexists(path) or path.name.casefold() == LOG.name.casefold():  # имя журнала занято всегда
        path, number = BOX / f"{Path(name).stem} ({number}){Path(name).suffix}", number + 1
    return path


def move(source, target):
    """На одном диске — только переименование: занятая папка останется целой, а не наполовину перенесённой."""
    try:
        os.rename(source, target)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        if getattr(os.lstat(source), "st_reparse_tag", 0) == 0xA0000003:
            raise Refused(f"Это ссылка на другую папку (junction), на другой диск её не перенести: {source}") from None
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
        raise Refused("Нужна причина: --why")
    paths = [full(value) for value in values]
    for path in paths:  # сначала проверить все, потом двигать
        check(path)
    if any(a != b and inside(a, b) for a in paths for b in paths) or len(set(paths)) != len(paths):
        raise Refused("Один путь лежит внутри другого или повторяется")
    BOX.mkdir(parents=True, exist_ok=True)
    for path in paths:
        target = free(path.name)
        # Запись раньше переноса: оборвётся на середине — в журнале видно, что и откуда уходило.
        note(target.name, path, why)
        try:
            move(path, target)
        except (Refused, OSError, shutil.Error):
            if os.path.lexists(target):  # другой диск: копия здесь, а прежнее место очищено не до конца или копия неполная
                note(target.name, path, "Перенос оборвался: часть здесь, часть может быть на прежнем месте. Обе нужны человеку")
                raise Refused(f"Перенос оборвался. Есть и {target}, и {path}: ничего там не трогай, покажи человеку") from None
            note(target.name, path, "НЕ перенесено: ошибка, строка выше не считается")
            raise
        print(f"Перенесено: {path} -> {target}")
    print(f"Журнал: {LOG}. Удаляет только человек. Вернуть: --back \"<имя>\"")


def back(name):
    if name in ("", ".", "..") or Path(name).name != name:
        raise Refused("Нужно только имя из папки «на удаление», без пути")
    source = BOX / name
    if not os.path.lexists(source):
        raise Refused(f"В папке нет: {name}")
    rows = [line.split("|") for line in LOG.read_text(encoding="utf-8").splitlines()] if LOG.is_file() else []
    origins = [row[3].strip().strip("`") for row in rows if len(row) >= 5 and row[2].strip().strip("`") == name]
    if not origins:
        raise Refused(f"В журнале не записано, откуда {name}. Спроси человека, куда вернуть")
    origin = Path(origins[-1])
    if not origin.is_absolute() or os.path.lexists(origin):
        raise Refused(f"Прежнее место занято: {origin}. Ничего не перезаписываю")
    origin.parent.mkdir(parents=True, exist_ok=True)
    move(source, origin)
    note(name, BOX / name, f"возвращено: {origin}")
    print(f"Возвращено: {origin}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--why", default="")
    parser.add_argument("--back", metavar="ИМЯ")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.list:
            names = sorted(p.name for p in BOX.iterdir() if p != LOG) if BOX.is_dir() else []
            print("\n".join(names) or "Пусто")
        elif args.back is not None:
            back(args.back)
        elif args.paths:
            put(args.paths, args.why)
        else:
            parser.error("Нужен путь")
    except (Refused, OSError, shutil.Error) as exc:
        print(f"Не сделано: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
