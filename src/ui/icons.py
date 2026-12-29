#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Единый набор SVG-иконок для кнопок, вкладок и разделов.
Иконки рендерятся через QSvgRenderer в QIcon/QPixmap.
"""

from PyQt5.QtCore import QByteArray, Qt, QSize
from PyQt5.QtGui import QIcon, QPixmap, QPainter
from PyQt5.QtSvg import QSvgRenderer

_SVG_PATHS = {
    'cloud': '<path d="M7 17h10a4 4 0 0 0 .5-7.97A6 6 0 0 0 5.6 10.5 3.5 3.5 0 0 0 7 17z"/>',
    'server': '<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M8 7.5h.01M8 16.5h.01"/>',
    'refresh': '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>',
    'settings': '<circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2-1.2L14.2 3h-4l-.4 2.6a7 7 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 0 0 2 1.2l.4 2.6h4l.4-2.6a7 7 0 0 0 2-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"/>',
    'test': '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4A2 2 0 0 0 19 18l-5-9V3"/><path d="M7.5 15h9"/>',
    'copy': '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',
    'help': '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.7 2.2c-.8.5-1.2 1-1.2 1.8"/><path d="M12 16.5h.01"/>',
    'overview': '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    'details': '<path d="M8 6h12M8 12h12M8 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
    'report': '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M9 13h7M9 17h7"/>',
    'sources': '<ellipse cx="12" cy="5" rx="7" ry="2.5"/><path d="M5 5v7c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V5"/><path d="M5 12v7c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5v-7"/>',
    'history': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    'logs': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M12 15h5"/>',
    'sidebar': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    'filter': '<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
    'folder': '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    'monitor': '<path d="M4 18V9M10 18V5M16 18v-6M22 18H2"/>',
    'compact': '<path d="M4 6h16M4 12h16M4 18h16"/><path d="M8 9l-2 3 2 3" opacity="0"/>',
    'check': '<path d="M5 13l4 4L19 7"/>',
    'error': '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    'download': '<path d="M12 4v11M7 11l5 5 5-5"/><path d="M4 20h16"/>',
    'play': '<path d="M7 4l12 8-12 8z"/>',
    'stop': '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    'trash': '<path d="M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13"/>',
    'chevron_down': '<path d="M6 9l6 6 6-6"/>',
}

_cache = {}


def make_svg(name: str, color: str = '#8a8fa3', size: int = 24) -> bytes:
    """Возвращает SVG-байты иконки по имени и цвету."""
    body = _SVG_PATHS.get(name)
    if body is None:
        return b''
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    return svg.encode('utf-8')


def get_pixmap(name: str, color: str = '#8a8fa3', size: int = 16) -> QPixmap:
    """Возвращает QPixmap иконки (с кэшированием)."""
    key = (name, color, size)
    pm = _cache.get(key)
    if pm is not None and not pm.isNull():
        return pm
    data = make_svg(name, color, size=24)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    if data:
        renderer = QSvgRenderer(QByteArray(data))
        painter = QPainter(pm)
        renderer.render(painter)
        painter.end()
    _cache[key] = pm
    return pm


def get_icon(name: str, color: str = '#8a8fa3', size: int = 16) -> QIcon:
    """Возвращает QIcon по имени иконки."""
    icon = QIcon()
    pm = get_pixmap(name, color, size)
    if not pm.isNull():
        icon.addPixmap(pm)
        icon.addPixmap(get_pixmap(name, color, size * 2), QIcon.Normal, QIcon.On)
    return icon


def clear_icon_cache():
    """Очищает кэш иконок (при смене темы)."""
    _cache.clear()
