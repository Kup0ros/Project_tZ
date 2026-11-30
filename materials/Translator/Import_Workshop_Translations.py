"""Copy Project Zomboid Workshop localizations into the test project's inbox."""
import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import importlib
import json
import os
import re
import shutil
import sys

TEST_PROJECT = Path(r"C:\Users\arsen\Desktop\Test\Project_tZ")
WORKSHOP_SUBDIR = Path("steamapps/workshop/content/108600")
TRANSLATE = Path("media/lua/shared/Translate")
LANGUAGES = frozenset(
    "AR CA CH CN CS DA DE EN ES ES_CL ES_MX FI FR HU ID IT JP KO NL NO PL PT PTBR RO RU STREW TH TR UA".split()
)


def version(value):
    if not re.fullmatch(r"\d+(?:\.\d+){0,2}", value):
        raise ValueError(value)
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (3 - len(parts))


def steam_workshop():
    roots = [Path(r"D:\SteamLibrary")]
    roots.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
    for root in list(roots):
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            for path in re.findall(r'"path"\s*"((?:\\.|[^"\\])*)"', vdf.read_text("utf-8-sig"), re.I):
                roots.append(Path(path.replace("\\\\", "\\")))
    return list(dict.fromkeys((root / WORKSHOP_SUBDIR).resolve() for root in roots if (root / WORKSHOP_SUBDIR).is_dir()))


@dataclass
class Mod:
    workshop_id: str
    directory: Path
    branch: str
    files: dict
    title: str = ""


def inspect_mod(workshop_id, directory, target):
    builds = []
    for child in directory.iterdir():
        if not child.is_dir():
            continue
        try:
            build = version(child.name)
        except ValueError:
            continue
        if build[0] == target[0] and build <= target:
            builds.append((build, child.name, child))
    branch = max(builds)[2] if builds else directory
    shared = directory / "common"
    files = {}
    for layer in (shared, branch):
        source = layer / TRANSLATE
        if not source.is_dir():
            continue
        for language_dir in sorted(source.iterdir()):
            language = language_dir.name.upper()
            if language not in LANGUAGES or not language_dir.is_dir():
                continue
            for path in sorted(language_dir.iterdir()):
                if path.is_file() and path.suffix.lower() in {".json", ".txt"}:
                    files[(language, path.name.casefold())] = path
    title = directory.name
    for layer in (branch, shared, directory):
        info = layer / "mod.info"
        if info.is_file():
            match = re.search(r"^\s*name\s*=\s*(.+)$", info.read_text("utf-8-sig", errors="replace"), re.M)
            if match:
                title = match[1].strip()
                break
    return Mod(workshop_id, directory, "root" if branch == directory else branch.name, files, title)


def safe_path(base, candidate):
    if not candidate.resolve().is_relative_to(base):
        raise ValueError(f"Шлях виходить за межі папки імпорту: {candidate}")
    return candidate


def import_mod(inbox, name, files):
    skipped, added, different = 0, 0, []
    for (language, _), source in files.items():
        target = safe_path(inbox, inbox / name / language / source.name)
        if target.exists():
            if not target.is_file():
                raise ValueError(f"Очікувався файл: {target}")
            skipped += 1
            if target.read_bytes() != source.read_bytes():
                different.append(target.relative_to(inbox))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            try:
                with source.open("rb") as original:
                    shutil.copyfileobj(original, output)
            except OSError:
                output.close()
                target.unlink()
                raise
        added += 1
    return added, skipped, different



def translation_tables(files, formats):
    tables = {}
    for (lang, name), path in sorted(files.items(), key=lambda item: item[1].suffix.lower() != ".json"):
        category = path.stem
        if category.casefold() in formats.META:
            continue
        if path.suffix.lower() == ".json":
            raw = json.loads(path.read_text("utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError(f"Очікувався об’єкт JSON: {path}")
            pairs = raw.items()
        elif name.endswith(f"_{lang.lower()}.txt"):
            category = category[: -len(lang) - 1]
            if category.casefold() == "igui":
                category = "IG_UI"
            prefix = formats.PREFIX.get(category, "")
            pairs = ((key.removeprefix(prefix), value) for key, value in formats.legacy(path, lang))
        else:
            continue
        table = tables.setdefault(lang, {})
        for key, value in pairs:
            if not isinstance(value, str):
                raise ValueError(f"Нетекстове значення в {path}: {key}")
            table.setdefault((category.casefold(), key), value)
    return tables


def local_files(folder, languages):
    files = {}
    for language in languages:
        directory = folder / language
        if directory.is_dir():
            for path in sorted(directory.iterdir()):
                if path.is_file() and path.suffix.lower() in {".json", ".txt"}:
                    files[language, path.name.casefold()] = path
    return files


class CompletedTranslations:
    def __init__(self, project):
        app = project / "materials" / "Translator" / "OfflineApp"
        if not (app / "formats.py").is_file():
            raise ValueError(f"Для перевірки готових перекладів потрібен {app / 'formats.py'}")
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(app))
        self.formats = importlib.import_module("formats")
        self.english = {}
        self.localized = {}
        source = project / "source" / "Mods lacal"
        installed = project / "Contents/mods/Project_tZ_mods/42.22.2/media/lua/shared/Translate"
        english_dirs = sorted(source.rglob("EN")) + [installed / "EN"]
        ignored = {".offlinebuild.pending", ".offlinebuild.previous", "txt"}
        for directory in english_dirs:
            parent = directory.parent
            relative = parent.relative_to(project)
            if not directory.is_dir() or ignored.intersection(part.casefold() for part in relative.parts):
                continue
            rows = self.read(local_files(parent, {"EN"}), directory)
            if rows and rows.get("EN"):
                self.english[parent] = rows["EN"]

    def read(self, files, location):
        try:
            return translation_tables(files, self.formats)
        except (OSError, ValueError, IndexError, TypeError) as error:
            print(f"  Не вдалося звірити {location}: {error}")
            return None

    def match(self, mod):
        if not any(language == "EN" for language, _ in mod.files):
            return None
        incoming = self.read(mod.files, mod.directory)
        if not incoming or not incoming.get("EN"):
            return None
        english = incoming["EN"]
        # Without an English counterpart, changes to the original of these keys
        # cannot be verified.
        if any(rows.keys() - english.keys() for rows in incoming.values()):
            return None
        for parent, existing in self.english.items():
            if not english.items() <= existing.items():
                continue
            if parent not in self.localized:
                self.localized[parent] = self.read(local_files(parent, LANGUAGES - {"EN"}), parent)
            localized = self.localized[parent]
            if localized and all(
                all(key in localized.get(lang, {}) and
                    (not text.strip() or localized[lang][key].strip())
                    for key, text in english.items())
                for lang in LANGUAGES - {"EN"}
            ):
                return parent
        return None


def main():
    parser = argparse.ArgumentParser(description="Імпорт локалізацій Project Zomboid зі Steam Workshop.")
    parser.add_argument("--project", type=Path, default=TEST_PROJECT)
    parser.add_argument("--workshop", type=Path, action="append", help="Папка steamapps/workshop/content/108600")
    parser.add_argument("--build", default="42.22.2")
    parser.add_argument("--id", nargs="+", metavar="WORKSHOP_ID", help="Імпортувати вибрані Workshop ID")
    parser.add_argument("--find", help="Фільтр за назвою або папкою мода")
    parser.add_argument("--apply", action="store_true", help="Скопіювати знайдені файли")
    args = parser.parse_args()
    project = args.project.resolve()
    inbox = project / "materials" / "Translator" / "Files for translation"
    if not inbox.is_dir() or inbox.resolve() != inbox:
        parser.error(f"Потрібна звичайна папка {inbox}")
    roots = args.workshop or steam_workshop()
    if not roots:
        parser.error("Steam Workshop не знайдено. Вкажи --workshop із шляхом до папки 108600.")
    target = version(args.build)
    mods, seen = [], set()
    for root in roots:
        for item in sorted(root.iterdir()):
            if not item.name.isdecimal() or item.name in seen or not (item / "mods").is_dir():
                continue
            seen.add(item.name)
            for directory in sorted(p for p in (item / "mods").iterdir() if p.is_dir()):
                mod = inspect_mod(item.name, directory, target)
                if mod.files:
                    mods.append(mod)
    names = Counter(mod.directory.name.casefold() for mod in mods)
    reserved = {"project zomboid_t", "project zomboid", "txt", "offlinebuild", ".offlinebuild.pending", ".offlinebuild.previous"}
    print(f"Папка імпорту: {inbox}")
    completed = CompletedTranslations(project)
    total_added, total_skipped, matches, already_translated = 0, 0, 0, 0
    for mod in mods:
        if args.id and mod.workshop_id not in args.id:
            continue
        if args.find and not any(args.find.casefold() in text.casefold() for text in (mod.title, mod.directory.name)):
            continue
        name = mod.directory.name
        if names[name.casefold()] > 1 or name.casefold() in reserved:
            name = f"{name} [{mod.workshop_id}]"
        matches += 1
        previous = completed.match(mod)
        if previous:
            already_translated += 1
            print(f"{mod.workshop_id} | {mod.title} | пропущено: уже перекладено ({previous.relative_to(project)})")
            continue
        has_en = "EN" in {language for language, _ in mod.files}
        print(f"{mod.workshop_id} | {mod.title} | {mod.branch} | {len(mod.files)} файлів | {'EN' if has_en else 'без EN'} | {name}")
        if args.apply:
            added, skipped, different = import_mod(inbox, name, mod.files)
            total_added += added
            total_skipped += skipped
            for path in different:
                print(f"  Збережено наявний файл із відмінним вмістом: {path}")
    if not matches:
        sys.exit("За вибраними умовами локалізацій не знайдено.")
    if args.apply:
        print(f"Модів до імпорту: {matches - already_translated}. Уже перекладено: {already_translated}. Скопійовано: {total_added}. Наявних файлів: {total_skipped}.")
    else:
        print(f"Модів до імпорту: {matches - already_translated}. Уже перекладено: {already_translated}. Попередній перегляд. Для копіювання додай --apply.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"Помилка: {error}")
