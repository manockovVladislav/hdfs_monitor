"""Модели сканирования и агрегированной аналитики."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class FileRecord:
    path: str
    owner_id: str
    project: str
    size_bytes: int
    modified_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class UserSummary:
    owner_id: str
    user_name: str
    small_files: int
    all_files: int
    total_bytes: int


@dataclass(frozen=True, slots=True)
class ProjectSummary:
    project: str
    owner_ids: tuple[str, ...]
    owner_names: tuple[str, ...]
    small_files: int
    all_files: int
    total_bytes: int
    share_percent: float
    small_share_percent: float


@dataclass(frozen=True, slots=True)
class FileAgeDetail:
    path: str
    project: str
    owner_id: str
    user_name: str
    modified_at: datetime | None
    age_days: int | None
    is_small: bool
    total_bytes: int


@dataclass(frozen=True, slots=True)
class AgeSummary:
    age_range: str
    file_count: int
    small_files: int
    total_bytes: int


@dataclass(frozen=True, slots=True)
class ExtensionSummary:
    extension: str
    file_count: int
    small_files: int
    total_bytes: int
    share_percent: float


@dataclass(frozen=True, slots=True)
class DashboardSnapshot:
    scanned_at: datetime
    root: str
    hive_root: str
    total_bytes: int
    total_files: int
    small_files: int
    mapped_users: int
    unknown_users: tuple[str, ...]
    users: tuple[UserSummary, ...]
    projects: tuple[ProjectSummary, ...]
    file_ages: tuple[FileAgeDetail, ...]
    ages: tuple[AgeSummary, ...]
    extensions: tuple[ExtensionSummary, ...]
    files_without_date: int
