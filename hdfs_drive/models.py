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
    small_files: int
    all_files: int
    total_bytes: int
    share_percent: float
    users: int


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
    total_bytes: int
    total_files: int
    small_files: int
    mapped_users: int
    unknown_users: tuple[str, ...]
    users: tuple[UserSummary, ...]
    projects: tuple[ProjectSummary, ...]
    ages: tuple[AgeSummary, ...]
    extensions: tuple[ExtensionSummary, ...]
    files_without_date: int
