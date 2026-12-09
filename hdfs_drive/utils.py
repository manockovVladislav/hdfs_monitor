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


def is_hdfs_subpath(path: str, root: str) -> bool:
    """Return whether an HDFS path is equal to or located below ``root``."""
    path_parts = urlsplit(path)
    root_parts = urlsplit(root)
    if path_parts.scheme and root_parts.scheme and path_parts.scheme != root_parts.scheme:
        return False
    if path_parts.netloc and root_parts.netloc and path_parts.netloc != root_parts.netloc:
        return False

    normalized_path = posixpath.normpath(path_parts.path or "/")
    normalized_root = posixpath.normpath(root_parts.path or "/")
    return normalized_path == normalized_root or normalized_path.startswith(
        normalized_root.rstrip("/") + "/"
    )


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
