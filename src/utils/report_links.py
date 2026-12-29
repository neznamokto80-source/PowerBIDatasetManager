#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Построение прямых ссылок на датасеты и отчёты (облако и PBIRS).
"""

from typing import Optional
from urllib.parse import quote


def cloud_dataset_url(workspace_id: str, dataset_id: str) -> Optional[str]:
    if not workspace_id or not dataset_id:
        return None
    return f"https://app.powerbi.com/groups/{workspace_id}/datasets/{dataset_id}"


def cloud_report_url(workspace_id: str, report_id: str) -> Optional[str]:
    if not workspace_id or not report_id:
        return None
    return f"https://app.powerbi.com/groups/{workspace_id}/reports/{report_id}"


def pbirs_base_url(client) -> Optional[str]:
    """Возвращает базовый URL сервера без /api/v2.0."""
    if client is None:
        return None
    base = getattr(client, 'base_url', None) or getattr(client, 'server_url', None)
    if not base:
        return None
    base = str(base).replace('/api/v2.0', '').rstrip('/')
    return base


def pbirs_report_url(base_url: Optional[str], path: str, report_type: str = 'PowerBIReports') -> Optional[str]:
    """Строит ссылку на отчёт в веб-интерфейсе PBIRS."""
    if not base_url or not path:
        return None
    path = str(path)
    if not path.startswith('/'):
        path = '/' + path
    encoded = quote(path, safe='/')
    if report_type == 'PowerBIReports':
        # Формат PBIRS: http://server/Reports/powerbi/Папка/Отчёт
        return f"{base_url}/powerbi{encoded}"
    # Paginated / SSRS report
    return f"{base_url}/Reports/Pages/Report.aspx?ItemPath={quote(path)}"
