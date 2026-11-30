"""Translate Project Zomboid JSON files using a local model and translation memory."""

import argparse
from collections import Counter, defaultdict
import ctypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
import tempfile


LANGUAGES = {
    "AR": "ar", "CA": "ca", "CH": "zh", "CN": "zh", "CS": "cs", "DA": "da",
    "DE": "de", "ES": "es", "ES_CL": "es", "ES_MX": "es", "FI": "fi",
    "FR": "fr", "HU": "hu", "ID": "id", "IT": "it", "JP": "ja", "KO": "ko",
    "NL": "nl", "NO": "no", "PL": "pl", "PT": "pt", "PTBR": "pt",
    "RO": "ro", "RU": "ru", "STREW": None, "TH": "th", "TR": "tr", "UA": "uk",
}
MARKERS = re.compile(
    r"%%|%(?:\d+\$)?[-+0-9.]*[sdifqn]|%\d+|\$?\{(?:\d+|[A-Za-z_][\w.-]*)\}"
    r"|</?[\w:]+(?:[: =][^<>]*)?>|\\[nrt]|\r\n|[\n\r\t]"
)
BRANDS = re.compile(
    r"(?<![\w.])(?:Project Zomboid|Steam Workshop|Steam|KI5|ZombieBuddy|Java|Lua"
    r"|VSync|FPS|GPU|CPU|RAM|VRAM|HUD|[A-Za-z0-9_.-]+\.(?:ini|txt|json|lua|exe|dll|jar|class))(?![\w.])",
    re.IGNORECASE,
)
PROTECTED = re.compile(MARKERS.pattern + "|" + BRANDS.pattern)
SCRIPTS = {
    "UA": r"[\u0400-\u04ff]", "RU": r"[\u0400-\u04ff]", "AR": r"[\u0600-\u06ff]",
    "CN": r"[\u3400-\u9fff]", "CH": r"[\u3400-\u9fff]",
    "JP": r"[\u3040-\u30ff\u3400-\u9fff]", "KO": r"[\uac00-\ud7af]", "TH": r"[\u0e00-\u0e7f]",
}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Повторний ключ {key}")
        result[key] = value
    return result


def read_json(path, optional=False):
    if optional and not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        if not isinstance(data, dict) or any(not isinstance(value, str) for value in data.values()):
            raise ValueError("очікується JSON-об’єкт із текстовими значеннями")
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    return data


def save_json(path, data, indent=4):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
    ) as stream:
        pending = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=indent)
            stream.write("\n")
        except BaseException:
            stream.close()
            pending.unlink(missing_ok=True)
            raise
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def find_english(root):
    folders = [root] if root.name.upper() == "EN" else sorted(root.rglob("EN"))
    return sorted({path for folder in folders if folder.is_dir() for path in folder.glob("*.json")})


def shielded_parts(text):
    position = 0
    for match in PROTECTED.finditer(text):
        yield False, text[position:match.start()]
        yield True, match[0]
        position = match.end()
    yield False, text[position:]


def needs_translation(key, value):
    return not key.startswith("HEADER_") and bool(re.search(r"[A-Za-z]", PROTECTED.sub("", value)))


def valid_translation(lang, original, translation, check_script=False):
    if Counter(MARKERS.findall(original)) != Counter(MARKERS.findall(translation)):
        return False
    if original.strip() and not translation.strip():
        return False
    if "\ufffd" in translation or "<unk>" in translation:
        return False
    if check_script and lang in SCRIPTS and len(re.findall(r"[A-Za-z]{3,}", PROTECTED.sub("", original))) >= 3:
        return bool(re.search(SCRIPTS[lang], PROTECTED.sub("", translation)))
    return True


def time_saving_memory(paths, lang):
    matches = defaultdict(set)
    for english_file, english in paths.items():
        localized_file = english_file.parent.parent / lang / english_file.name
        local = read_json(localized_file, optional=True)
        for key, value in english.items():
            translation = local.get(key)
            if translation and translation != value and valid_translation(lang, value, translation):
                matches[english_file.name, value].add(translation)
    return {key: next(iter(values)) for key, values in matches.items() if len(values) == 1}


class OfflineModel:
    def __init__(self, runtime, device):
        sys.path.insert(0, str(runtime / "python"))
        self.dll_directory = None
        import ctranslate2
        import sentencepiece
        from opencc import OpenCC

        model = runtime / "model"
        self.tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(model / "spm.128k.model"))
        self.simplified = OpenCC("t2s")
        self.traditional = OpenCC("s2twp")
        self.batch_size = 1536
        self.device = device
        try:
            if device != "cpu":
                dlls = runtime / "nvidia_runtime"
                if os.name == "nt" and dlls.is_dir():
                    self.dll_directory = os.add_dll_directory(str(dlls))
                    self.dll_handles = [
                        ctypes.WinDLL(str(dlls / name))
                        for name in ("cublasLt64_12.dll", "cublas64_12.dll")
                    ]
                self.translator = ctranslate2.Translator(
                    str(model), device="cuda", compute_type="int8_float16"
                )
                self.device = "cuda"
                self.translate("pl", ["Open settings."])
                print("Обчислення на GPU.", flush=True)
                return
        except (OSError, RuntimeError) as error:
            if device == "cuda":
                raise
            print(f"GPU недоступний ({error}). Перехід на CPU.", flush=True)
            self.translator = None

        self.translator = ctranslate2.Translator(
            str(model), device="cpu", compute_type="int8", intra_threads=4, inter_threads=2
        )
        self.device = "cpu"
        print("Обчислення на CPU.", flush=True)

    def translate(self, language, sentences, source="en"):
        prefix = f"__{language}__"
        groups = []
        for text in sentences:
            pieces = []
            while len(text) > 420:
                boundary = max(text.rfind(" ", 260, 421), 260)
                pieces.append(text[:boundary])
                text = text[boundary:].lstrip()
            pieces.append(text)
            groups.append(pieces)
        tokens = [
            [f"__{source}__"] + self.tokenizer.encode(text, out_type=str)
            for pieces in groups for text in pieces
        ]
        results = self.translator.translate_batch(
            tokens, target_prefix=[[prefix] for _ in tokens], beam_size=3,
            max_batch_size=self.batch_size, batch_type="tokens", max_decoding_length=192,
        )
        decoded = iter(
            self.tokenizer.decode([token for token in row.hypotheses[0] if token not in (prefix, "</s>", "<s>")])
            for row in results
        )
        return [" ".join(next(decoded) for _ in pieces) for pieces in groups]


