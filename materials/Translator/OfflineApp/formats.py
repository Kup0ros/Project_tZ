"""Read flat Build 42 JSON and legacy PZ translation tables."""
import json
import re
from pathlib import Path

from engine import LANGUAGES

LANGS = ("EN", *LANGUAGES)
# Legacy files usually include the category prefix in the key.
PREFIX = {"Recipes": "Recipe_", "ItemName": "ItemName_", "EvolvedRecipeName": "EvolvedRecipeName_"}
HEADER = {"IG_UI": "IGUI"}
ENC = {"UA":"cp1251","RU":"cp1251","PL":"cp1250","CS":"cp1250","HU":"cp1250",
       "RO":"cp1250","TR":"cp1254","JP":"cp932","KO":"cp949","CH":"cp950",
       "CN":"gb18030","AR":"cp1256","TH":"cp874"}
STRING = r'"(?:\\.|[^"\\])*"'
TOKEN = re.compile(r'/\*.*?\*/|--\[\[.*?\]\]|--[^\n]*|\s+|' + STRING + r'|\.\.|[={}\[\],;]|[^\s={}\[\],;"]+', re.S)
META = {"language", "credits_translator"}
def unquote(s):
    return re.sub(r'\\(["\\nrt])', lambda m: {"n":"\n","r":"\r","t":"\t"}.get(m[1],m[1]), s[1:-1])

def legacy_text(path, lang):
    raw = path.read_bytes()
    try:
        data = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeDecodeError:
        data = raw.decode(ENC.get(lang,"cp1252"))
    return data

def legacy(path, lang):
    tokens = [m[0] for m in TOKEN.finditer(legacy_text(path, lang)) if not m[0].isspace() and not m[0].startswith(("--", "/*"))]
    if not tokens:
        return []
    if tokens[1:3] == ["=", "{"]:
        pos = 3
    elif tokens[1:2] == ["{"]:
        pos = 2
    else:
        raise ValueError("Невідомий формат таблиці TXT")
    pairs = []
    while pos < len(tokens) and tokens[pos] != "}":
        key = tokens[pos]
        pos += 1
        if key == "[":
            if tokens[pos+1] != "]":
                raise ValueError("Некоректний ключ TXT")
            key = unquote(tokens[pos])
            pos += 2
        if tokens[pos] != "=" or not tokens[pos+1].startswith('"'):
            raise ValueError("Очікувався текст для " + key)
        value = unquote(tokens[pos+1])
        pos += 2
        while tokens[pos:pos+1] == [".."]:
            value += unquote(tokens[pos+1])
            pos += 2
        if tokens[pos:pos+1] in ([","], [";"]):
            pos += 1
        pairs.append((key,value))
    if tokens[pos:] not in (["}"], ["}",";"]) and not (pos == len(tokens) and pairs):
        raise ValueError("Незавершена таблиця TXT")
    return pairs

def recover_localized_txt(path, lang, note, error):
    # Read only complete rows with balanced quotes so English can supply discarded keys.
    row = re.compile(r'\s*([\w.\-]+)\s*=\s*(' + STRING + r')\s*[,;]?\s*(?:--.*)?')
    pairs = []
    for line in legacy_text(path, lang).splitlines():
        match = row.fullmatch(line)
        if match:
            key, value = match.groups()
            pairs.append((key, unquote(value)))
        elif re.match(r'\s*[\w.\-]+\s*=\s*"', line):
            note("Пропущено пошкоджений рядок TXT", str(path), line.strip())
    if not pairs:
        raise error
    note("Прочитано коректні рядки пошкодженого TXT", str(path), str(error))
    return pairs


def json_pairs(raw):
    try:
        return json.loads(raw, object_pairs_hook=list)
    except json.JSONDecodeError:
        # Remove a trailing comma outside quoted strings.
        pattern = re.compile(STRING + r'|(,)\s*(?=[}\]])')
        cleaned = pattern.sub(lambda match: "" if match.group(1) else match.group(), raw)
        return json.loads(cleaned, object_pairs_hook=list)


def collect(root, note, tick, deep=True):
    result = {}
    if not root.is_dir():
        return result
    folders = root.rglob("*") if deep else root.iterdir()
    for directory in sorted(p for p in folders if p.is_dir() and p.name in LANGS):
        lang = directory.name
        for path in sorted(directory.iterdir(), key=lambda p:(p.suffix.lower() != ".json", p.name)):
            tick()
            cat = path.stem
            if cat.casefold() in META:
                continue
            try:
                if path.suffix.lower() == ".json":
                    raw = path.read_text("utf-8-sig")
                    if not raw.lstrip().startswith("{"):
                        raise ValueError("Очікується об’єкт JSON")
                    pairs = json_pairs(raw)
                elif path.suffix.lower() == ".txt" and cat.upper().endswith("_" + lang):
                    cat = cat[:-len(lang)-1]
                    if cat.lower()=="igui": cat="IG_UI"
                    try:
                        pairs = legacy(path,lang)
                    except (IndexError, ValueError) as error:
                        if lang == "EN":
                            raise
                        pairs = recover_localized_txt(path, lang, note, error)
                else:
                    continue
                entries = result.setdefault((lang,cat),{})
                seen = set()
                for key,value in pairs:
                    if key in seen:
                        note("Повторний ключ",str(path),key)
                    seen.add(key)
                    if not isinstance(value,str):
                        raise ValueError("Нетекстове поле " + key)
                    if path.suffix.lower() == ".txt":
                        key = key.removeprefix(PREFIX.get(cat,""))
                    if key in entries:
                        if value != entries[key]:
                            note("Різні значення у вхідних файлах", str(path), key, entries[key], value)
                    else:
                        entries[key] = value
            except (ValueError,IndexError,TypeError) as exc:
                raise ValueError(f"{path}: {exc}") from exc
    return result

def export(root, tables, tick):
    for (lang,cat), entries in tables.items():
        tick()
        for fmt in ("JSON","TXT"):
            folder = root / fmt / "Translate" / lang
            folder.mkdir(parents=True, exist_ok=True)
            if fmt == "JSON":
                (folder/(cat+".json")).write_text(json.dumps(entries, ensure_ascii=False, indent=4)+"\n","utf-8")
            else:
                header = HEADER.get(cat,cat)+"_"+lang
                # Map descriptions in older builds are separate title/description text files.
                if "title" in entries and "description" in entries and not re.fullmatch(r"\w+",cat):
                    town = folder/cat
                    town.mkdir(exist_ok=True)
                    for k in ("title","description"):
                        (town/(k+".txt")).write_text(entries[k],"utf-8")
                    continue
                lines = [header + " = {"]
                for key,value in entries.items():
                    name = PREFIX.get(cat,"")
                    key = (key if not name or key.startswith(name) else name+key)
                    if not re.fullmatch(r"[\w.\-]+",key):
                        key = "["+json.dumps(key,ensure_ascii=False)+"]"
                    lines.append("    "+key+" = "+json.dumps(value,ensure_ascii=False)+",")
                (folder/(cat+"_"+lang+".txt")).write_text("\n".join(lines+["}",""]),"utf-8")

