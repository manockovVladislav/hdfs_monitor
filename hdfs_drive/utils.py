"""Чистые функции проверки путей и форматирования."""

from __future__ import annotations

import posixpath
from urllib.parse import urlsplit

from .errors import UnsafePathError


def validate_root_path(root: str) -> str:
    clean_root = root.strip().rstrip("/")
    if not clean_root:
        raise UnsafePathError("Корневая HDFS-папка не может быть пустой")
    parts = urlsplit(clean_root)
    normalized = posixpath.normpath(parts.path or "/")
    if normalized == "/" or parts.query or parts.fragment:
        raise UnsafePathError(
            "Укажите конкретную HDFS-папку, а не корень файловой системы"
        )
    return clean_root


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} Б"
    if size < 1024**2:
        return f"{size / 1024:.1f} КБ"
    if size < 1024**3:
        return f"{size / 1024**2:.1f} МБ"
    return f"{size / 1024**3:.2f} ГБ"


def format_integer(value: int) -> str:
    return f"{value:,}".replace(",", " ")
