"""Read-only сканирование HDFS и демонстрационный источник."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Protocol
from urllib.parse import urlsplit

from .client import HdfsClient
from .config import AppConfig
from .models import FileRecord
from .utils import is_hdfs_subpath


@dataclass(frozen=True, slots=True)
class StorageScan:
    records: list[FileRecord]
    folder_size_bytes: int


class FileScanner(Protocol):
    root: str

    def is_available(self) -> bool: ...
    def scan(self) -> StorageScan: ...


class HdfsScanner:
    def __init__(self, config: AppConfig, client: HdfsClient | None = None) -> None:
        self.root = config.hdfs.root
        self.hive_root = config.hdfs.hive_root
        self.project_path_level = config.analysis.project_path_level
        self.read_modified_at = config.analysis.age_extensions_enabled
        self.client = client or HdfsClient(config.hdfs.command_timeout)

    def is_available(self) -> bool:
        return self.client.exists(self.root) and (
            self.hive_root == self.root or self.client.exists(self.hive_root)
        )

    def scan(self) -> StorageScan:
        output = self.client.list_recursive(self.hive_root)
        return StorageScan(
            records=parse_hdfs_listing(
                output,
                self.hive_root,
                self.project_path_level,
                parse_modified_at=self.read_modified_at,
            ),
            folder_size_bytes=self.client.folder_size(self.root),
        )


class DemoScanner:
    def __init__(self, root: str, hive_root: str) -> None:
        self.root = root
        self.hive_root = hive_root

    def is_available(self) -> bool:
        return True

    def scan(self) -> StorageScan:
        now = datetime.now()
        gib = 1024**3
        mib = 1024**2
        specifications = [
            ("risk-model", "u001", [8 * mib] * 120 + [3 * gib, 7 * gib]),
            ("risk-model", "u002", [24 * mib] * 48 + [12 * gib]),
            ("data-mart", "u003", [2 * mib] * 215 + [18 * gib, 22 * gib]),
            ("data-mart", "u001", [90 * mib] * 34 + [6 * gib]),
            ("etl-core", "u404", [1 * mib] * 75 + [4 * gib, 9 * gib]),
        ]
        records: list[FileRecord] = []
        for project, owner, sizes in specifications:
            for index, size in enumerate(sizes, start=1):
                records.append(
                    FileRecord(
                        path=f"{self.hive_root}/{project}/part-{owner}-{index:05d}.parquet",
                        owner_id=owner,
                        project=project,
                        size_bytes=size,
                        modified_at=now
                        - timedelta(days=(index * 17 + len(project) * 11) % 520),
                    )
                )
        return StorageScan(records, sum(item.size_bytes for item in records))


def parse_hdfs_listing(
    output: str,
    root: str,
    project_path_level: int,
    *,
    parse_modified_at: bool = True,
) -> list[FileRecord]:
    records: list[FileRecord] = []
    for line in output.splitlines():
        parts = line.split(maxsplit=7)
        if len(parts) < 8 or not parts[0].startswith("-"):
            continue
        try:
            size = int(parts[4])
        except ValueError:
            continue
        remote_path = parts[7]
        if not is_hdfs_subpath(remote_path, root):
            continue
        records.append(
            FileRecord(
                path=remote_path,
                owner_id=parts[2].strip(),
                project=_project_from_path(remote_path, root, project_path_level),
                size_bytes=max(size, 0),
                modified_at=(
                    _parse_modified(parts[5], parts[6])
                    if parse_modified_at
                    else None
                ),
            )
        )
    return records


def _parse_modified(date_value: str, time_value: str) -> datetime | None:
    try:
        return datetime.strptime(
            f"{date_value} {time_value}", "%Y-%m-%d %H:%M"
        )
    except ValueError:
        return None


def _project_from_path(remote_path: str, root: str, level: int) -> str:
    root_path = posixpath.normpath(urlsplit(root).path)
    file_path = posixpath.normpath(urlsplit(remote_path).path)
    root_prefix = root_path.rstrip("/") + "/"
    if not file_path.startswith(root_prefix):
        return "(вне структуры)"
    relative = file_path[len(root_prefix) :]
    segments = PurePosixPath(relative).parts
    index = level - 1
    # Последний сегмент — имя файла; проект существует только до него.
    return segments[index] if len(segments) > level else "(корень)"
