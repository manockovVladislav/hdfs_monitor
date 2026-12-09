"""Объединение HDFS с пользователями и расчёт показателей."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import PurePosixPath

from .config import AppConfig
from .models import (
    AgeSummary,
    DashboardSnapshot,
    ExtensionSummary,
    FileAgeDetail,
    FileRecord,
    ProjectSummary,
    UserSummary,
)
from .storage import DemoScanner, HdfsScanner
from .users import load_user_directory, normalize_user_id


DEMO_USERS = {
    "u001": "Анна Смирнова",
    "u002": "Михаил Волков",
    "u003": "Елена Соколова",
}


def collect_snapshot(config: AppConfig) -> DashboardSnapshot:
    scanner = (
        DemoScanner(config.hdfs.root, config.hdfs.hive_root)
        if config.hdfs.test_mode
        else HdfsScanner(config)
    )
    if not scanner.is_available():
        raise RuntimeError(f"Нет доступа к HDFS-папке: {scanner.root}")
    user_names = (
        DEMO_USERS if config.hdfs.test_mode else load_user_directory(config.users)
    )
    scan = scanner.scan()
    return aggregate_records(
        scan.records,
        config,
        user_names,
        folder_size_bytes=scan.folder_size_bytes,
    )


def aggregate_records(
    records: list[FileRecord],
    config: AppConfig,
    user_names: dict[str, str],
    *,
    folder_size_bytes: int | None = None,
) -> DashboardSnapshot:
    threshold = config.analysis.small_file_threshold_bytes
    replication_factor = config.analysis.replication_factor
    width = config.users.id_width
    user_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"small": 0, "files": 0, "bytes": 0}
    )
    project_stats: dict[str, dict[str, object]] = defaultdict(
        lambda: {"small": 0, "files": 0, "bytes": 0, "users": set()}
    )
    age_extensions_enabled = config.analysis.age_extensions_enabled
    age_labels = (
        _age_labels(config.analysis.age_buckets_days)
        if age_extensions_enabled
        else ()
    )
    age_stats: dict[str, dict[str, int]] = {
        label: {"small": 0, "files": 0, "bytes": 0}
        for label in age_labels
    }
    extension_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"small": 0, "files": 0, "bytes": 0}
    )
    normalized_names = {
        normalize_user_id(owner_id, width): name for owner_id, name in user_names.items()
    }

    now = datetime.now()
    total_bytes = 0
    small_files = 0
    file_ages: list[FileAgeDetail] = []
    for record in records:
        owner_id = normalize_user_id(record.owner_id, width) or "(нет owner)"
        is_small = record.size_bytes < threshold
        replicated_bytes = record.size_bytes * replication_factor
        total_bytes += replicated_bytes
        small_files += int(is_small)

        user = user_stats[owner_id]
        user["files"] += 1
        user["bytes"] += replicated_bytes
        user["small"] += int(is_small)

        project = project_stats[record.project]
        project["files"] = int(project["files"]) + 1
        project["bytes"] = int(project["bytes"]) + replicated_bytes
        project["small"] = int(project["small"]) + int(is_small)
        project_users = project["users"]
        assert isinstance(project_users, set)
        project_users.add(owner_id)

        if age_extensions_enabled:
            age_label = _age_label(
                record.modified_at,
                now,
                config.analysis.age_buckets_days,
                age_labels,
            )
            age = age_stats[age_label]
            age["files"] += 1
            age["bytes"] += replicated_bytes
            age["small"] += int(is_small)

            file_ages.append(
                FileAgeDetail(
                    path=record.path,
                    project=record.project,
                    owner_id=owner_id,
                    user_name=normalized_names.get(owner_id, "Не найден в Excel"),
                    modified_at=record.modified_at,
                    age_days=_file_age_days(record.modified_at, now),
                    is_small=is_small,
                    total_bytes=replicated_bytes,
                )
            )

            extension = (
                PurePosixPath(record.path).suffix.casefold()
                or "(без расширения)"
            )
            extension_data = extension_stats[extension]
            extension_data["files"] += 1
            extension_data["bytes"] += replicated_bytes
            extension_data["small"] += int(is_small)

    unknown = tuple(
        sorted(owner_id for owner_id in user_stats if owner_id not in normalized_names)
    )
    users = tuple(
        sorted(
            (
                UserSummary(
                    owner_id=owner_id,
                    user_name=normalized_names.get(owner_id, "Не найден в Excel"),
                    small_files=stats["small"],
                    all_files=stats["files"],
                    total_bytes=stats["bytes"],
                )
                for owner_id, stats in user_stats.items()
            ),
            key=lambda item: (-item.small_files, item.user_name.casefold(), item.owner_id),
        )
    )
    projects = tuple(
        sorted(
            (
                ProjectSummary(
                    project=project,
                    owner_ids=tuple(sorted(stats["users"])),  # type: ignore[arg-type]
                    owner_names=tuple(
                        normalized_names.get(owner_id, "Не найден в Excel")
                        for owner_id in sorted(stats["users"])  # type: ignore[arg-type]
                    ),
                    small_files=int(stats["small"]),
                    all_files=int(stats["files"]),
                    total_bytes=int(stats["bytes"]),
                    share_percent=(
                        int(stats["bytes"]) / total_bytes * 100
                        if total_bytes
                        else 0.0
                    ),
                    small_share_percent=(
                        int(stats["small"]) / small_files * 100
                        if small_files
                        else 0.0
                    ),
                )
                for project, stats in project_stats.items()
            ),
            key=lambda item: (-item.small_files, -item.all_files, item.project.casefold()),
        )
    )
    ages = tuple(
        AgeSummary(
            age_range=label,
            file_count=age_stats[label]["files"],
            small_files=age_stats[label]["small"],
            total_bytes=age_stats[label]["bytes"],
        )
        for label in age_labels
    )
    extensions = (
        _extension_summaries(
            extension_stats,
            total_bytes,
            config.analysis.extension_top_n,
        )
        if age_extensions_enabled
        else ()
    )
    return DashboardSnapshot(
        scanned_at=datetime.now().astimezone(),
        root=config.hdfs.root,
        hive_root=config.hdfs.hive_root,
        total_bytes=(
            folder_size_bytes * replication_factor
            if folder_size_bytes is not None
            else total_bytes
        ),
        total_files=len(records),
        small_files=small_files,
        mapped_users=sum(owner_id in normalized_names for owner_id in user_stats),
        unknown_users=unknown,
        users=users,
        projects=projects,
        file_ages=tuple(
            sorted(
                file_ages,
                key=lambda item: (
                    item.age_days is None,
                    -(item.age_days or 0),
                    item.project.casefold(),
                    item.path.casefold(),
                ),
            )
        ),
        ages=ages,
        extensions=extensions,
        files_without_date=(
            age_stats["Дата неизвестна"]["files"]
            if age_extensions_enabled
            else 0
        ),
    )


def _age_labels(boundaries: tuple[int, ...]) -> tuple[str, ...]:
    labels: list[str] = []
    start = 0
    for boundary in boundaries:
        labels.append(
            f"{start}–{boundary} дней" if start else f"До {boundary} дней"
        )
        start = boundary + 1
    labels.extend((f"Более {boundaries[-1]} дней", "Дата неизвестна"))
    return tuple(labels)


def _age_label(
    modified_at: datetime | None,
    now: datetime,
    boundaries: tuple[int, ...],
    labels: tuple[str, ...],
) -> str:
    if modified_at is None:
        return "Дата неизвестна"
    comparable = modified_at.replace(tzinfo=None)
    age_days = max((now - comparable).days, 0)
    for index, boundary in enumerate(boundaries):
        if age_days <= boundary:
            return labels[index]
    return labels[-2]


def _file_age_days(modified_at: datetime | None, now: datetime) -> int | None:
    if modified_at is None:
        return None
    comparable = modified_at.replace(tzinfo=None)
    return max((now - comparable).days, 0)


def _extension_summaries(
    stats: dict[str, dict[str, int]],
    total_bytes: int,
    top_n: int,
) -> tuple[ExtensionSummary, ...]:
    ordered = sorted(
        stats.items(),
        key=lambda item: (-item[1]["files"], -item[1]["bytes"], item[0]),
    )
    visible = ordered[:top_n]
    remaining = ordered[top_n:]
    if remaining:
        visible.append(
            (
                "(другие)",
                {
                    "files": sum(item[1]["files"] for item in remaining),
                    "small": sum(item[1]["small"] for item in remaining),
                    "bytes": sum(item[1]["bytes"] for item in remaining),
                },
            )
        )
    return tuple(
        ExtensionSummary(
            extension=extension,
            file_count=data["files"],
            small_files=data["small"],
            total_bytes=data["bytes"],
            share_percent=(data["bytes"] / total_bytes * 100 if total_bytes else 0.0),
        )
        for extension, data in visible
    )
