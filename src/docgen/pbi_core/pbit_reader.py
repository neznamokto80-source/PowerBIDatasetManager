"""Чтение пакета ``.pbit``.

Файл ``.pbit`` — это ZIP, внутри которого лежат JSON-части без расширений.
``DataModelSchema`` и ``Report/Layout`` записаны в UTF-16 без BOM (иногда с
BOM или в UTF-8), поэтому кодировка определяется по содержимому, а не по имени.
"""
from __future__ import annotations

import base64
import json
import zipfile
from dataclasses import dataclass
from urllib.parse import unquote
from typing import Any, Dict, Optional

MODEL_PART = "datamodelschema"
LAYOUT_PART = "report/layout"
VERSION_PART = "version"
DAX_PREFIX = "daxqueries/"
DIAGRAM_PART = "diagramlayout"
THEME_PREFIX = "report/staticresources/sharedresources/basethemes/"
RESOURCE_PREFIX = "report/staticresources/registeredresources/"


class PbitReadError(Exception):
    """Файл не является пакетом Power BI или повреждён."""


@dataclass
class PbitPackage:
    """Разобранные части пакета."""

    path: str
    parts: Dict[str, Any]

    @property
    def model_schema(self) -> Dict[str, Any]:
        return self.parts.get("model", {})

    @property
    def layout(self) -> Dict[str, Any]:
        return self.parts.get("layout", {})

    @property
    def version(self) -> str:
        return str(self.parts.get("version", ""))

    @property
    def dax_queries(self) -> Dict[str, str]:
        """Сохранённые в отчёте DAX-запросы: имя файла → текст."""
        return self.parts.get("dax_queries", {})

    @property
    def diagram(self) -> Dict[str, Any]:
        """``DiagramLayout`` — расположение таблиц на диаграмме модели."""
        return self.parts.get("diagram", {})

    @property
    def theme(self) -> Dict[str, Any]:
        """JSON базовой темы отчёта (``BaseThemes/<имя>.json``)."""
        return self.parts.get("theme", {})

    @property
    def custom_theme(self) -> Dict[str, Any]:
        """Пользовательская тема из ``RegisteredResources`` (если есть)."""
        return self.parts.get("custom_theme", {})

    @property
    def static_resources(self) -> Dict[str, str]:
        """Встроенные изображения отчёта: имя → data URI."""
        return self.parts.get("static_resources", {})

    @property
    def metadata(self) -> Dict[str, Any]:
        """``Metadata`` — признак создания файла и версия релиза."""
        return self.parts.get("metadata", {})

    @property
    def settings(self) -> Dict[str, Any]:
        """``Settings`` — настройки запросов и версия Power BI Desktop."""
        return self.parts.get("settings", {})


def decode_text(raw: bytes) -> str:
    """Декодирование части пакета: UTF-16 (BOM/без), UTF-8, затем cp1251."""
    if not raw:
        return ""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw.decode("utf-8-sig")
    # UTF-16 без BOM: у латиницы и служебных символов каждый второй байт
    # нулевой, у кириллицы — нет. Поэтому кодировку выбираем по числу
    # непечатных символов, а не по доле нулей в одном из наборов байт.
    sample = raw[:64]
    if b"\x00" in sample:
        best: Optional[tuple] = None
        for encoding in ("utf-16-le", "utf-16-be"):
            try:
                text = raw.decode(encoding)
            except UnicodeDecodeError:
                continue
            bad = sum(1 for char in text[:200]
                      if char == "\x00"
                      or (ord(char) < 32 and char not in "\r\n\t"))
            if best is None or bad < best[0]:
                best = (bad, text)
        if best is not None and best[0] == 0:
            return best[1]
    for encoding in ("utf-8", "utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def decode_json(raw: bytes) -> Dict[str, Any]:
    """JSON-объект из части пакета; пустой словарь, если часть не JSON."""
    text = decode_text(raw).strip().lstrip("\ufeff")
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def normalize_name(name: str) -> str:
    """Имя части ZIP в нижнем регистре с прямыми слэшами."""
    return name.replace("\\", "/").strip().lower()


def read_package(path: str) -> PbitPackage:
    """Открыть ``.pbit`` и разобрать нужные части.

    Отсутствие ``DataModelSchema`` — не ошибка сама по себе: у отчёта с живым
    подключением модели в файле нет. Решение принимает вызывающий код.
    """
    parts: Dict[str, Any] = {}
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        raise PbitReadError(f"Не удалось открыть «{path}» как пакет .pbit: {error}") from error

    with archive:
        names = {normalize_name(name): name for name in archive.namelist()}
        model_name = names.get(MODEL_PART)
        layout_name = names.get(LAYOUT_PART)
        version_name = names.get(VERSION_PART)

        if model_name:
            parts["model"] = decode_json(archive.read(model_name))
        if layout_name:
            parts["layout"] = decode_json(archive.read(layout_name))
        if version_name:
            parts["version"] = decode_text(archive.read(version_name)).strip()

        diagram_name = names.get(DIAGRAM_PART)
        if diagram_name:
            parts["diagram"] = decode_json(archive.read(diagram_name))
        for key, part in (("metadata", "metadata"), ("settings", "settings")):
            part_name = names.get(part)
            if part_name:
                parts[key] = decode_json(archive.read(part_name))

        theme_name = next((name for name in names
                           if name.startswith(THEME_PREFIX)
                           and name.endswith(".json")), None)
        if theme_name:
            parts["theme"] = decode_json(archive.read(names[theme_name]))

        # Пользовательская тема лежит рядом с картинками отчёта. В Layout
        # хранится только её имя, поэтому выбираем JSON, совпадающий с
        # ``Layout.theme``, иначе — первый файл темы.
        layout_theme = ""
        if isinstance(parts.get("layout"), dict):
            layout_theme = str(parts["layout"].get("theme") or "").casefold()
        custom_names = [
            raw for raw in archive.namelist()
            if normalize_name(raw).startswith(RESOURCE_PREFIX)
            and normalize_name(raw).endswith(".json")
        ]
        ordered_names = [raw for raw in custom_names
                         if layout_theme and layout_theme in normalize_name(raw)]
        ordered_names += [raw for raw in custom_names
                          if raw not in ordered_names]
        for custom_name in ordered_names:
            candidate = decode_json(archive.read(custom_name))
            if candidate.get("visualStyles") or candidate.get("dataColors"):
                parts["custom_theme"] = candidate
                break

        # Логотип и другие картинки отчёта лежат в RegisteredResources:
        # в макете они показываются как в самом отчёте.
        images: Dict[str, str] = {}
        for raw_name in archive.namelist():
            normalized = normalize_name(raw_name)
            if not normalized.startswith(RESOURCE_PREFIX):
                continue
            suffix = normalized.rsplit(".", 1)[-1]
            mime = {"png": "image/png", "jpg": "image/jpeg",
                    "jpeg": "image/jpeg", "gif": "image/gif",
                    "svg": "image/svg+xml"}.get(suffix)
            if not mime:
                continue
            payload = base64.b64encode(archive.read(raw_name)).decode("ascii")
            images[raw_name.replace("\\", "/").rsplit("/", 1)[-1]] = (
                f"data:{mime};base64,{payload}")
        if images:
            parts["static_resources"] = images

        # Сохранённые DAX-запросы лежат отдельными файлами внутри пакета.
        queries: Dict[str, str] = {}
        for raw_name in archive.namelist():
            normalized = normalize_name(raw_name)
            if not normalized.startswith(DAX_PREFIX) or not normalized.endswith(".dax"):
                continue
            title = raw_name.replace("\\", "/").rsplit("/", 1)[-1]
            # Имена сохранённых запросов лежат в ZIP в URL-кодировке.
            title = unquote(title[:-4]).strip() or "DAX-запрос"
            queries[title] = decode_text(archive.read(raw_name)).strip()
        if queries:
            parts["dax_queries"] = queries

    if not parts.get("model") and not parts.get("layout"):
        raise PbitReadError(
            "В пакете нет ни DataModelSchema, ни Report/Layout — файл не похож на шаблон Power BI."
        )
    return PbitPackage(path=path, parts=parts)


def read_package_safe(path: str) -> Optional[PbitPackage]:
    """Как :func:`read_package`, но возвращает ``None`` вместо исключения."""
    try:
        return read_package(path)
    except PbitReadError:
        return None
