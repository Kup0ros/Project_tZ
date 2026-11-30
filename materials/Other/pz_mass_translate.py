"""Mass translation helper for Project Zomboid JSON translation files.

No external packages are required. Run with: py pz_mass_translate.py
"""

from __future__ import annotations

import ctypes
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext


def enable_high_dpi() -> None:
    """Ask Windows to render this program sharply at any display scale."""
    try:
        # Per-monitor v2 DPI awareness: Windows renders Tk at the monitor's native scale.
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def read_json(path: Path) -> dict[str, str]:
    """Read a PZ translation JSON file, including UTF-8 files with BOM."""
    with path.open("r", encoding="utf-8-sig") as source:
        data = json.load(source)
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError("Файл має містити JSON-об’єкт: {\"ключ\": \"текст\"}.")
    return data


def translation_template(source: dict[str, str]) -> str:
    """Plain values only, one line per entry, in the JSON insertion order."""
    # A real line break inside a value would break the one-value-per-line format.
    return "\n".join(value.replace("\n", "\\n") for value in source.values()) + "\n"


def parse_translated_text(text: str, source: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Match translated plain-text lines to source keys by their position."""
    lines: list[str] = []
    in_fence = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if not line:
            continue
        lines.append(raw_line.replace("\\n", "\n"))

    if len(lines) != len(source):
        return {}, [
            f"У перекладі {len(lines)} непорожніх рядків, а потрібно рівно {len(source)}.",
            "Не прибирай рядки й не об’єднуй їх: переклад підставляється за порядком.",
        ]
    return dict(zip(source.keys(), lines)), []


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Project Zomboid — масовий переклад JSON")
        self.minsize(760, 520)
        self.source_path: Path | None = None
        self.source: dict[str, str] = {}
        self.status = tk.StringVar(value="1. Обери англійський JSON-файл.")
        self._build()

    def _build(self) -> None:
        header = tk.Label(self, text="Project Zomboid: масовий переклад JSON", font=("Segoe UI", 14, "bold"))
        header.pack(anchor="w", padx=14, pady=(14, 4))
        tk.Label(self, text="Експорт рядків → переклад у будь-якому перекладачі → імпорт → готовий український JSON.", wraplength=720, justify="left").pack(anchor="w", padx=14)

        buttons = tk.Frame(self)
        buttons.pack(fill="x", padx=14, pady=12)
        tk.Button(buttons, text="1. Відкрити англійський JSON", command=self.open_source).pack(side="left")
        tk.Button(buttons, text="2. Зберегти англійські рядки", command=self.export_template).pack(side="left", padx=8)
        tk.Button(buttons, text="3. Відкрити перекладений текст", command=self.import_translation).pack(side="left")
        tk.Button(buttons, text="Копіювати все", command=self.copy_all).pack(side="left", padx=(8, 0))
        tk.Button(buttons, text="Вставити з буфера", command=self.paste_from_clipboard).pack(side="left", padx=(8, 0))

        tk.Label(self, text="Встав сюди перекладені рядки в тому самому порядку:").pack(anchor="w", padx=14)
        self.text = scrolledtext.ScrolledText(self, wrap="word", font=("Consolas", 10), undo=True)
        self.text.pack(fill="both", expand=True, padx=14, pady=(4, 8))

        footer = tk.Frame(self)
        footer.pack(fill="x", padx=14, pady=(0, 14))
        tk.Button(footer, text="4. Створити український JSON", command=self.create_json, font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(footer, textvariable=self.status, anchor="w").pack(side="left", padx=12, fill="x", expand=True)

        self.text.bind("<Control-KeyPress>", self.text_shortcuts)

    def text_shortcuts(self, event: tk.Event) -> str | None:
        """Handle Windows editing shortcuts regardless of keyboard layout."""
        if event.keycode == 65:  # Ctrl+A
            return self.select_all(event)
        if event.keycode == 90:  # Ctrl+Z
            try:
                self.text.edit_undo()
            except tk.TclError:
                pass  # No edits left to undo.
            return "break"
        action = {
            67: "<<Copy>>",
            86: "<<Paste>>",
            88: "<<Cut>>",
        }.get(event.keycode)
        if action:
            self.text.event_generate(action)
            return "break"
        return None

    def select_all(self, _event: tk.Event | None = None) -> str:
        """Select the whole editor content so Ctrl+C works predictably."""
        self.text.focus_set()
        self.text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def copy_all(self) -> None:
        content = self.text.get("1.0", "end-1c")
        if not content:
            messagebox.showwarning("Немає тексту", "Спочатку відкрий англійський JSON.")
            return
        self.clipboard_clear()
        self.clipboard_append(content)
        self.update()
        self.status.set("Увесь текст скопійовано. Тепер встав його в перекладач через Ctrl+V.")

    def paste_from_clipboard(self) -> None:
        try:
            content = self.clipboard_get()
        except tk.TclError:
            messagebox.showwarning("Буфер порожній", "Скопіюй переклад у буфер обміну та спробуй ще раз.")
            return
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", content)
        self.status.set("Текст із буфера вставлено. Тепер створи український JSON.")

    def open_source(self) -> None:
        filename = filedialog.askopenfilename(title="Обери англійський JSON", filetypes=[("JSON", "*.json"), ("Усі файли", "*.*")])
        if not filename:
            return
        try:
            self.source_path = Path(filename)
            self.source = read_json(self.source_path)
        except (OSError, json.JSONDecodeError, ValueError) as error:
            messagebox.showerror("Не вдалося відкрити файл", str(error))
            return
        self.status.set(f"Відкрито {self.source_path.name}: {len(self.source)} рядків.")
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", translation_template(self.source))

    def export_template(self) -> None:
        if not self.source:
            messagebox.showwarning("Спочатку відкрий файл", "Спочатку натисни «Відкрити англійський JSON».")
            return
        default = f"{self.source_path.stem}.txt" if self.source_path else ".txt"
        filename = filedialog.asksaveasfilename(title="Зберегти текст для перекладу", defaultextension=".txt", initialfile=default, filetypes=[("Текст", "*.txt")])
        if filename:
            Path(filename).write_text(translation_template(self.source), encoding="utf-8")
        self.status.set("Збережено лише англійські рядки. Переклади їх, не змінюючи кількість і порядок рядків.")

    def import_translation(self) -> None:
        filename = filedialog.askopenfilename(title="Обери перекладений текст", filetypes=[("Текст або JSON", "*.txt *.json"), ("Усі файли", "*.*")])
        if filename:
            try:
                content = Path(filename).read_text(encoding="utf-8-sig")
            except OSError as error:
                messagebox.showerror("Не вдалося відкрити файл", str(error))
                return
            self.text.delete("1.0", tk.END)
            self.text.insert("1.0", content)
            self.status.set("Перекладений текст завантажено. Тепер створи JSON.")

    def create_json(self) -> None:
        if not self.source:
            messagebox.showwarning("Спочатку відкрий файл", "Спочатку натисни «Відкрити англійський JSON».")
            return
        translated, problems = parse_translated_text(self.text.get("1.0", tk.END), self.source)
        if problems:
            messagebox.showerror("Не можу зібрати файл", "\n".join(problems[:12]) + ("\n…" if len(problems) > 12 else ""))
            return
        output = {key: translated[key] for key in self.source}
        default = self.source_path.name if self.source_path else "Translation_UA.json"
        filename = filedialog.asksaveasfilename(title="Зберегти український JSON", defaultextension=".json", initialfile=default, filetypes=[("JSON", "*.json")])
        if filename:
            with Path(filename).open("w", encoding="utf-8") as target:
                json.dump(output, target, ensure_ascii=False, indent=4)
                target.write("\n")
            self.status.set(f"Готово: {Path(filename).name}")
            messagebox.showinfo("Готово", "Український JSON створено. Поклади його в Translate/UA/ з тією самою назвою.")


if __name__ == "__main__":
    enable_high_dpi()
    App().mainloop()
