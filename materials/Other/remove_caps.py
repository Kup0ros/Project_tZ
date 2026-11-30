import json
import os
import re
import sys
import tkinter as tk
from tkinter import filedialog

# Теги форматування на кшталт <BHC>, <RGB:1,1,1>, <LINE> та екрановані символи на кшталт \\n, %1
TOKEN_PATTERN = re.compile(r"(<[^>]+>|\\[nrt]|%\d+)")


def to_sentence_case_preserving_tags(text: str) -> str:
    """Переводить текст у нижній регістр (всі мови Unicode), залишаючи великою
    лише першу літеру тексту та не змінюючи теги форматування <...> і плейсхолдери.
    """
    if not text:
        return text

    parts = TOKEN_PATTERN.split(text)
    result = []
    first_letter_done = False

    for part in parts:
        if not part:
            continue
        # Технічні теги та спецпослідовності залишаємо без змін
        if TOKEN_PATTERN.fullmatch(part):
            result.append(part)
            continue

        lowered = part.lower()
        if not first_letter_done:
            chars = list(lowered)
            for idx, ch in enumerate(chars):
                if ch.isalpha():
                    chars[idx] = ch.upper()
                    first_letter_done = True
                    break
            result.append("".join(chars))
        else:
            result.append(lowered)

    return "".join(result)


def process_json_file(file_path: str, in_place: bool = True) -> str:
    """Читає JSON-файл, прибирає капс у всіх строкових значеннях і зберігає результат."""
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    processed_data = {}
    for key, value in data.items():
        if isinstance(value, str):
            processed_data[key] = to_sentence_case_preserving_tags(value)
        else:
            processed_data[key] = value

    if in_place:
        output_path = file_path
    else:
        base, ext = os.path.splitext(file_path)
        output_path = f"{base}_nocaps{ext}"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(processed_data, f, ensure_ascii=False, indent=4)

    return output_path


def main():
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
    else:
        root = tk.Tk()
        root.withdraw()
        file_path = filedialog.askopenfilename(
            title="Оберіть JSON-файл для прибирання капса",
            filetypes=[("JSON файли", "*.json"), ("Усі файли", "*.*")],
        )

    if not file_path:
        print("Файл не вибрано.")
        return

    output_path = process_json_file(file_path, in_place=True)
    print(f"Готово! Капс прибрано у файлі:\n{output_path}")


if __name__ == "__main__":
    main()
