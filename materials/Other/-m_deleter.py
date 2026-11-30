from pathlib import Path

folder = Path(__file__).resolve().parent

for file in list(folder.iterdir()):
    if not file.is_file() or not file.stem.endswith("-m"):
        continue

    target = file.with_name(file.stem[:-2] + file.suffix)

    if target.exists():
        print(f"Пропущено: {target.name} вже існує")
        continue

    try:
        file.rename(target)
        print(f"{file.name} → {target.name}")
    except OSError as error:
        print(f"Помилка: {file.name}: {error}")

input("Готово. Натисни Enter...")