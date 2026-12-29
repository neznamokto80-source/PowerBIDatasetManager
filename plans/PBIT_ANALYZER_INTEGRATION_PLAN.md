# План интеграции PBIT-Analyzer: документация из PBIT

Источник: https://github.com/neznamokto80-source/PBIT-Analyzer (ветка `main`).
Цель: из `.pbit` (шаблона Power BI без данных) получать документацию по модели и отчёту
(таблицы, столбцы, меры, связи, источники, листы, визуалы, lineage, Excel/HTML/Markdown).

## Что уже есть в PBIT-Analyzer

- Python 3.10+, лицензия проекта (проверить перед копированием кода).
- Пакет `_work/pbi_modules/`:
  - `dispatcher.py` — `analyze_file(...)`, выбирает PBIT/PBIX;
  - `analyzer.py` — `analyze_pbit_file(...)`: распаковка `.pbit`, чтение
    `DataModelSchema` (UTF-16 JSON) и `Layout`, возвращает словарь DataFrame:
    `tables_ref`, `columns`, `sources`, `relationships`, `measures`, `sheets`,
    `visuals`, `conditional`, `lineage`, `lineage_upstream`, `lineage_downstream`,
    `stats`, `excel_path`;
  - `extract/` — модель и layout; `lineage.py`, `formatters.py`, `excel_report.py`;
  - `gui.py`, `ui/`, `styles.qss` — PyQt6-интерфейс (для интеграции не нужен).
- Headless CLI: `run_cli.py <file.pbit|.pbix> [-o OUT] [--no-excel] [--focus ID] [--on-disk] [--quiet]`.
  Excel-файл: `pbi_report_<имя>_<YYYYMMDD_HHMMSS>.xlsx` в `OUT` или рядом с исходником.
  Коды возврата: 0 — успех, 1 — ошибка анализа, 2 — аргументы/файл, 3 — формат/повреждён.
  Qt в CLI не импортируется.
- Зависимости: `pandas==2.3.3`, `openpyxl==3.1.5`, `pbixray==0.15.5`, `PyQt6==6.7.1`
  (PyQt6 нужен только GUI, не CLI).

## Ограничения текущего проекта

- У нас PyQt5 и Python 3.14; у анализатора PyQt6 и Python 3.10+.
  Импортировать `pbi_modules` в процесс приложения нельзя: конфликт PyQt5/PyQt6.
- Тяжёлые зависимости (`pandas`, `pbixray`) не хочется добавлять в основной runtime.
- `pbi-tools extract` и `compile` требуют Windows + Power BI Desktop (уже учтено в
  `src/utils/pbix_to_pbit.py`).

## Варианты интеграции

### Вариант A — вызов CLI в отдельном процессе (рекомендую)

- Анализатор лежит рядом: локальная копия репозитория или собранный EXE
  (`run_cli.py` / `build_exe.py`). В настройках:
  `pbit_analyzer_dir` (или путь к EXE) и `pbit_analyzer_python` (интерпретатор с зависимостями).
- Наш модуль `src/utils/pbit_documentation.py` запускает:
  `python <repo>/run_cli.py <file.pbit> -o <out_dir>`
  через `QProcess` (не блокирует окно, можно отменить).
- Плюсы: нет конфликта PyQt5/PyQt6 и версий Python; обновление анализатора = замена папки.
- Минусы: нужна установка окружения анализатора или его EXE.

### Вариант B — встроить только headless-часть (vendoring)

- Скопировать `_work/pbi_modules/{dispatcher,analyzer,extractors,file_kind,lineage,formatters,excel_report,schemas,constants,focus,ids,extract/*}.py`
  в `src/third_party/pbit_analyzer/` без `gui.py`, `help_dialog.py`, `styles.qss`, `ui/`.
- Добавить в зависимости `pandas`, `openpyxl`, `pbixray`.
- Плюсы: один процесс, без установки второго Python. Минусы: +размер сборки, конфликты
  версий зависимостей, ручное обновление кода.

### Вариант C — свой простой генератор без pandas (позже)

- Разбирать `.pbit` (ZIP + `DataModelSchema`/`Layout`) и самим формировать
  Markdown/HTML. Подходит, если нужен только краткий документ. Дороже в поддержке.
  Для полного набора (lineage, визуалы, условное форматирование) лучше A/B.

## Этапы работ (вариант A)

### 1. Модуль-обёртка `src/utils/pbit_documentation.py`

- `find_analyzer(settings) -> (python_exe, run_cli_path)`: путь из настроек или поиск.
- `build_analyze_command(python_exe, run_cli, pbit_path, out_dir, create_excel=True, focus="")`.
- `analyze_pbit(pbit_path, out_dir, ..., on_log=None, on_progress=None)`:
  - проверить `.pbit` и наличие анализатора;
  - запустить `QProcess` с `setProcessChannelMode(MergedChannels)`, читать UTF-8;
  - вернуть `{"ok", "exit_code", "excel_path", "log"}`; понятные сообщения по кодам 2/3;
  - не удалять исходный `.pbit`.
- Необязательный режим `--on-disk` для больших файлов.

### 2. Настройки

- `DEFAULT_SETTINGS`: `pbit_analyzer_dir` (папка репозитория/EXE), `pbit_analyzer_python` (путь к python.exe).
- В «Настройки → Общие» добавить группу «Документация из PBIT:
  PBIT-Analyzer» (2 поля + «Обзор…»). Проверка кнопкой «Проверить»:
  `run_cli.py --self-test` или наличие EXE.

### 3. UI: диалог «Документация из PBIT»

- Пункт меню/кнопка «Создать документацию»:
  в контекстном меню отчётов PBIRS и облака (рядом с «Скачать шаблон .pbit»),
  в «Детали PBIRS» и, при наличии локального `.pbit`, в «Детали».
- Диалог `src/ui/pbit_doc_dialog.py`:
  - поле файла `.pbit` (или `.pbix`) + «Обзор…»;
  - папка результата (по умолчанию `docs/generated` или папка файла);
  - флажок «Создать Excel», поле «Фокус lineage» (необязательно);
  - прогресс/лог, кнопки «Создать», «Отменить», «Открыть папку», «Открыть Excel».
- Если выбран отчёт без `.pbit`: предложить сначала скачать шаблон (уже есть
  `convert_pbix_to_pbit` через pbi-tools), затем сразу передать его анализатору.

### 4. Пакетный режим

- Для отмеченных отчётов PBIRS/облака: «Создать документацию для отмеченных» —
  по одному `.pbit` и подпапке на отчёт; общий отчёт об ошибках.
- Не запускать параллельно больше 1–2 анализаторов (pandas/pbixray прожорливы).

### 5. Документация: Excel + Markdown/HTML

- Этап 1: только Excel от анализатора + ссылка из лога/тоста.
- Этап 2: HTML/Markdown-отчёт из тех же DataFrame (без GUI анализатора):
  - титул: имя файла, дата, версия модели;
  - разделы: таблицы, столбцы, меры (с DAX), связи, источники, листы/визуалы,
    lineage; таблицы HTML в стиле тем приложения;
  - сохранять `<name>_documentation.md` и `.html` рядом с Excel;
  - предпросмотр HTML в новой вкладке диалога справки или отдельном окне.
- Секреты: строки подключения не маскировать по умолчанию только если пользователь
  явно попросил; иначе заменять учётные данные/пароли на `***`.

### 6. Тесты и проверка

- Юнит-тесты обёртки с подменой `QProcess`/`subprocess`: команда, коды 0/1/2/3,
  отсутствие анализатора, пробелы и кириллица в путях.
- Интеграционный тест: сгенерировать `.pbit` из тестового `.pbix` через pbi-tools,
  прогнать `run_cli.py`, проверить наличие xlsx и листов.
- Проверить на больших моделях (`--on-disk`), на PBIT из PBIRS и из облака.
- Обновить README, `src/utils/help_text.py`, CHANGELOG; поднять версию.

## Риски и заметки

- `pbi-tools extract/compile` — экспериментальные функции; всегда проверять
  результат на конкретной версии Power BI Desktop.
- У `.pbit` нет данных: документация описывает только модель и отчёт.
- Пути с пробелами/кириллицей: передавать аргументы списком, не через shell.
- Кодировка вывода анализатора: `run_cli.py` переводит stdout/stderr в UTF-8.
- Юридически: перед копированием кода (вариант B) проверить лицензию репозитория
  PBIT-Analyzer и сохранить атрибуцию.


---

## Статус выполнения (реализовано)

План выполнен без зависимости от внешнего проекта PBIT-Analyzer:

- Создан самостоятельный модуль `src/docgen` (только стандартная библиотека Python):
  - `parser.py` — чтение `.pbit` (ZIP: `DataModelSchema`, `Layout` в UTF-16/UTF-8), таблицы, столбцы, меры, связи, источники, запросы M, страницы, визуалы и поля, расчёт lineage;
  - `renderer.py` — генерация Markdown и автономного HTML (стили встроены);
  - `generator.py` — `generate_documentation(...)`, файлы `<имя>_documentation.md` и `<имя>_documentation.html`;
  - `__main__.py` — CLI: `python -m src.docgen report.pbit -o docs/generated [--focus ID]`.
- Поддерживается только `.pbit`; `.pbix` отклоняется с подсказкой преобразовать его через pbi-tools.
- UI: диалог «Документация из PBIT» (`src/ui/pbit_doc_dialog.py`), кнопка «Документация» на панели, пункты контекстного меню PBIRS и облака:
  - PBIRS: «Создать документацию (.pbit)», «Создать документацию для отмеченных (N)»;
  - облако: «Создать документацию из облака (MD, HTML)».
- Пакетный режим: выбранные отчёты скачиваются, конвертируются в `.pbit` через pbi-tools и документируются в выбранную папку.
- Проверено: `py_compile`, unit-тест разбора/рендера на тестовом `.pbit`, CLI, offscreen-тест диалога. Реальные отчёты и pbi-tools не проверялись.
