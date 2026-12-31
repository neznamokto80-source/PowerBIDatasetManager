#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка новой версии на GitHub Releases.
"""

import re
import requests

GITHUB_LATEST_URL = (
    "https://api.github.com/repos/neznamokto80-source/PowerBIDatasetManager/releases/latest"
)
RELEASES_PAGE = (
    "https://github.com/neznamokto80-source/PowerBIDatasetManager/releases/latest"
)


def parse_version(tag: str):
    """'v1.2.3' → (1, 2, 3). Нечисловые части отбрасываются."""
    numbers = re.findall(r'\d+', str(tag or ''))
    return tuple(int(n) for n in numbers) if numbers else (0,)


def is_newer(latest_tag: str, current_version: str) -> bool:
    """True, если версия в теге новее текущей."""
    return parse_version(latest_tag) > parse_version(current_version)


def check_latest_release(timeout: int = 10) -> dict:
    """Запрашивает последний релиз на GitHub. Может бросить исключение сети."""
    response = requests.get(
        GITHUB_LATEST_URL,
        timeout=timeout,
        headers={'Accept': 'application/vnd.github+json',
                 'User-Agent': 'PowerBI-Dataset-Manager'},
    )
    response.raise_for_status()
    data = response.json()
    return {
        'tag': data.get('tag_name') or '',
        'url': data.get('html_url') or RELEASES_PAGE,
        'name': data.get('name') or '',
    }
