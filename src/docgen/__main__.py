#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI модуля документации: python -m src.docgen report.pbit -o docs_out"""

from __future__ import annotations

import argparse
import os
import sys

from .generator import generate_documentation
from .parser import PbitParseError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.docgen",
        description="Документация из .pbit или .pbix (вариант 1, чистый Python): модели, меры, отчёт, lineage.",
    )
    parser.add_argument("file", help="Путь к файлу .pbit")
    parser.add_argument("-o", "--output-dir", default=None,
                        help="Папка для результатов (по умолчанию — папка .pbit)")
    parser.add_argument("--focus", default="",
                        help="Фокус lineage: имя/ID меры, столбца или таблицы")
    parser.add_argument("--formats", default="html",
                        help="Оставлено для совместимости: документация создаётся только в HTML")
    args = parser.parse_args(argv)

    path = args.file
    if not os.path.isfile(path):
        print(f"Файл не найден: {path}", file=sys.stderr)
        return 2
    ext = path.lower().rsplit('.', 1)[-1] if '.' in path else ''
    if ext not in ('pbit', 'pbix'):
        print("Ожидается файл .pbit или .pbix", file=sys.stderr)
        return 2
    try:
        result = generate_documentation(
            path,
            output_dir=args.output_dir,
            formats=[x.strip() for x in args.formats.split(",") if x.strip()],
            focus=args.focus,
        )
    except PbitParseError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 3
    except Exception as error:  # noqa: BLE001
        print(f"Ошибка генерации: {error}", file=sys.stderr)
        return 1
    print(result["summary"])
    for warning in result.get("warnings") or []:
        print(f"Предупреждение: {warning}")
    for file_path in result["files"]:
        print(f"Файл: {file_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
