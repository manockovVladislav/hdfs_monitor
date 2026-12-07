"""Streamlit-представление информационной панели HDFS."""

from __future__ import annotations

import time
from pathlib import PurePosixPath

import pandas as pd
import streamlit as st

from .analytics import collect_snapshot
from .config import AppConfig
from .errors import MonitorError
from .models import DashboardSnapshot, ProjectSummary, UserSummary
from .theme import apply_theme
from .utils import format_integer, format_size


PROJECT_FILES_WARNING = 1_000
PROJECT_FILES_CRITICAL = 5_000


@st.cache_data(show_spinner=False)
def _cached_snapshot(
    config: AppConfig, refresh_bucket: int, refresh_nonce: int
) -> DashboardSnapshot:
    del refresh_bucket, refresh_nonce
    return collect_snapshot(config)


def _render_sidebar(config: AppConfig) -> None:
    with st.sidebar:
        st.markdown(
            '<div class="monitor-brand"><span class="monitor-mark"></span>'
            "<span>HDFS Monitor</span></div>",
            unsafe_allow_html=True,
        )
        if st.button("↻  Обновить данные", width="stretch"):
            st.session_state.refresh_nonce += 1
            _cached_snapshot.clear()
            st.rerun()

        st.caption("КОНТРОЛИРУЕМАЯ ПАПКА")
        st.code(config.hdfs.root, language=None, wrap_lines=True)
        st.caption(
            f"Small file: меньше {config.analysis.small_file_threshold_mb:g} МБ"
        )
        st.caption(
            f"Физический объём: репликация ×{config.analysis.replication_factor}"
        )
        st.caption(f"Автообновление: {config.display.refresh_seconds} сек.")
        st.divider()
        theme = st.radio(
            "Оформление",
            ["Светлая", "Тёмная"],
            horizontal=True,
            key="theme_selector",
        )
        if theme == "Тёмная" and not st.session_state.dark_theme:
            st.session_state.dark_theme = True
            st.rerun()
        if theme == "Светлая" and st.session_state.dark_theme:
            st.session_state.dark_theme = False
            st.rerun()

        if config.hdfs.test_mode:
            st.markdown(
                '<span class="test-pill">ДЕМО-РЕЖИМ</span>',
                unsafe_allow_html=True,
            )
            st.caption("HDFS и Excel не читаются")
        else:
            st.caption("● Подключение: реальный HDFS")
            st.caption(f"Excel: {config.users.excel_path}")
        st.markdown(
            '<div class="readonly-note">🛡️ Только чтение. Нет команд создания, '
            "загрузки, изменения или удаления объектов HDFS.</div>",
            unsafe_allow_html=True,
        )


def _render_occupancy(snapshot: DashboardSnapshot, config: AppConfig) -> None:
    capacity = config.analysis.folder_capacity_bytes
    used_percent = snapshot.total_bytes / capacity * 100 if capacity else None
    size_label = format_size(snapshot.total_bytes)
    if capacity:
        size_label += f" / {format_size(capacity)}"

    columns = st.columns(4)
    columns[0].metric(
        "Физический объём папки",
        size_label,
        f"{used_percent:.2f}%" if used_percent is not None else "ёмкость не задана",
        delta_color="off",
    )
    columns[1].metric("Всего файлов", format_integer(snapshot.total_files))
    columns[2].metric(
        "Small files",
        format_integer(snapshot.small_files),
        f"{snapshot.small_files / snapshot.total_files * 100:.1f}% файлов"
        if snapshot.total_files
        else "0% файлов",
        delta_color="off",
    )
    columns[3].metric("Проектов", format_integer(len(snapshot.projects)))

    if used_percent is not None:
        st.progress(
            min(max(used_percent / 100, 0.0), 1.0),
            text=(
                f"Использовано {used_percent:.2f}% настроенной ёмкости папки"
            ),
        )
        if used_percent > 100:
            st.warning(
                "Занятый объём превышает folder_capacity_gb из config.toml."
            )


def _render_notifications(snapshot: DashboardSnapshot, config: AppConfig) -> None:
    if not config.alerts.enabled:
        return

    messages: list[tuple[str, str]] = []
    capacity = config.analysis.folder_capacity_bytes
    if capacity:
        fill_percent = snapshot.total_bytes / capacity * 100
        if fill_percent >= config.alerts.folder_fill_percent:
            severity = "error" if fill_percent >= 100 else "warning"
            messages.append(
                (
                    severity,
                    f"Заполненность папки {fill_percent:.2f}% — лимит "
                    f"{config.alerts.folder_fill_percent:g}%.",
                )
            )

    if snapshot.small_files >= config.alerts.small_files_count:
        messages.append(
            (
                "warning",
                f"Количество small files {format_integer(snapshot.small_files)} — "
                f"лимит {format_integer(config.alerts.small_files_count)}.",
            )
        )

    critical_projects = [
        project
        for project in snapshot.projects
        if project.all_files > PROJECT_FILES_CRITICAL
    ]
    warning_projects = [
        project
        for project in snapshot.projects
        if PROJECT_FILES_WARNING < project.all_files <= PROJECT_FILES_CRITICAL
    ]
    if critical_projects:
        details = ", ".join(
            f"{project.project} ({format_integer(project.all_files)})"
            for project in critical_projects
        )
        messages.append(
            (
                "error",
                f"В проектах больше {format_integer(PROJECT_FILES_CRITICAL)} файлов: "
                f"{details}.",
            )
        )
    if warning_projects:
        details = ", ".join(
            f"{project.project} ({format_integer(project.all_files)})"
            for project in warning_projects
        )
        messages.append(
            (
                "warning",
                f"В проектах больше {format_integer(PROJECT_FILES_WARNING)} файлов: "
                f"{details}.",
            )
        )

    if len(snapshot.unknown_users) > config.alerts.unknown_users_count:
        messages.append(
            (
                "warning",
                f"ID без имени в Excel: {len(snapshot.unknown_users)} — "
                f"допустимо {config.alerts.unknown_users_count}. "
                + ", ".join(snapshot.unknown_users),
            )
        )

    with st.container(border=True):
        st.markdown("#### Уведомления")
        if not messages:
            st.success("Все показатели находятся в заданных пределах.", icon="✅")
        for severity, message in messages:
            if severity == "error":
                st.error(message, icon="🚨")
            else:
                st.warning(message, icon="⚠️")


def _user_rows(
    users: tuple[UserSummary, ...],
    search: str,
    total_small_files: int,
) -> list[dict[str, object]]:
    needle = search.casefold().strip()
    return [
        {
            "Пользователь": user.user_name,
            "HDFS ID": user.owner_id,
            "Small files": user.small_files,
            "Доля всех small files, %": (
                user.small_files / total_small_files * 100
                if total_small_files
                else 0.0
            ),
            "Всего файлов": user.all_files,
            "Физический объём, ГБ": user.total_bytes / 1024**3,
        }
        for user in users
        if not needle or needle in f"{user.user_name} {user.owner_id}".casefold()
    ]


def _project_rows(
    projects: tuple[ProjectSummary, ...], search: str
) -> list[dict[str, object]]:
    needle = search.casefold().strip()
    return [
        {
            "Проект": project.project,
            "Владелец": ", ".join(project.owner_names),
            "HDFS ID": ", ".join(project.owner_ids),
            "Small files": project.small_files,
            "Доля всех small files, %": project.small_share_percent,
            "Всего файлов": project.all_files,
            "Физический объём, ГБ": project.total_bytes / 1024**3,
            "Доля физического объёма, %": project.share_percent,
        }
        for project in projects
        if not needle
        or needle
        in " ".join(
            (project.project, *project.owner_names, *project.owner_ids)
        ).casefold()
    ]


def _style_project_row(row: pd.Series) -> list[str]:
    file_count = int(row["Всего файлов"])
    if file_count > PROJECT_FILES_CRITICAL:
        style = "background-color: #f8d7da; color: #842029"
    elif file_count > PROJECT_FILES_WARNING:
        style = "background-color: #fff3cd; color: #664d03"
    else:
        style = ""
    return [style] * len(row)


def _render_tables(snapshot: DashboardSnapshot, config: AppConfig) -> None:
    user_tab, project_tab, file_tab = st.tabs(
        [
            f"По пользователям · {len(snapshot.users)}",
            f"По проектам · {len(snapshot.projects)}",
            "Возраст файлов и расширения",
        ]
    )
    with user_tab:
        search = st.text_input(
            "Поиск пользователя",
            placeholder="Поиск по имени или HDFS ID",
            key="user_search",
        )
        rows = _user_rows(snapshot.users, search, snapshot.small_files)
        st.dataframe(
            rows,
            width="stretch",
            hide_index=True,
            height=config.display.table_height,
            column_config={
                "Small files": st.column_config.NumberColumn(format="%d"),
                "Доля всех small files, %": st.column_config.ProgressColumn(
                    format="%.2f%%", min_value=0, max_value=100
                ),
                "Всего файлов": st.column_config.NumberColumn(format="%d"),
                "Физический объём, ГБ": st.column_config.NumberColumn(
                    format="%.3f"
                ),
            },
        )
        st.caption(
            f"Показано: {len(rows)} · доля = small files пользователя / "
            "все small files"
        )

    with project_tab:
        search = st.text_input(
            "Поиск проекта",
            placeholder="Поиск по проекту, имени или HDFS ID",
            key="project_search",
        )
        rows = _project_rows(snapshot.projects, search)
        project_columns = [
            "Проект",
            "Владелец",
            "HDFS ID",
            "Small files",
            "Доля всех small files, %",
            "Всего файлов",
            "Физический объём, ГБ",
            "Доля физического объёма, %",
        ]
        project_frame = pd.DataFrame(rows, columns=project_columns)
        project_data = (
            project_frame.style.apply(_style_project_row, axis=1)
            if not project_frame.empty
            else project_frame
        )
        st.dataframe(
            project_data,
            width="stretch",
            hide_index=True,
            height=config.display.table_height,
            column_config={
                "Small files": st.column_config.NumberColumn(format="%d"),
                "Доля всех small files, %": st.column_config.ProgressColumn(
                    format="%.2f%%", min_value=0, max_value=100
                ),
                "Всего файлов": st.column_config.NumberColumn(format="%d"),
                "Физический объём, ГБ": st.column_config.NumberColumn(
                    format="%.3f"
                ),
                "Доля физического объёма, %": st.column_config.ProgressColumn(
                    format="%.2f%%", min_value=0, max_value=100
                ),
            },
        )
        st.caption(
            f"Показано: {len(rows)} · доля small files рассчитана от общего числа · "
            f"жёлтый: > {format_integer(PROJECT_FILES_WARNING)} "
            f"файлов · красный: > {format_integer(PROJECT_FILES_CRITICAL)} файлов"
        )

    with file_tab:
        oldest = snapshot.ages[-2]
        metric_columns = st.columns(3)
        metric_columns[0].metric(
            f"Старше {config.analysis.age_buckets_days[-1]} дней",
            format_integer(oldest.file_count),
            format_size(oldest.total_bytes),
            delta_color="off",
        )
        metric_columns[1].metric(
            "Дата неизвестна",
            format_integer(snapshot.files_without_date),
        )
        metric_columns[2].metric(
            "Групп расширений",
            format_integer(len(snapshot.extensions)),
        )

        age_column, extension_column = st.columns(2)
        with age_column:
            st.markdown("#### Возраст файлов")
            st.dataframe(
                [
                    {
                        "Файл": PurePosixPath(item.path).name,
                        "Проект": item.project,
                        "Пользователь": item.user_name,
                        "HDFS ID": item.owner_id,
                        "Изменён": (
                            item.modified_at.strftime("%d.%m.%Y %H:%M")
                            if item.modified_at
                            else "Дата неизвестна"
                        ),
                        "Возраст, дней": item.age_days,
                        "Small file": "Да" if item.is_small else "Нет",
                        "Физический объём, ГБ": item.total_bytes / 1024**3,
                    }
                    for item in snapshot.file_ages
                ],
                width="stretch",
                hide_index=True,
                height=config.display.table_height,
                column_config={
                    "Возраст, дней": st.column_config.NumberColumn(format="%d"),
                    "Физический объём, ГБ": st.column_config.NumberColumn(
                        format="%.3f"
                    ),
                },
            )

        with extension_column:
            st.markdown("#### Расширения")
            st.dataframe(
                [
                    {
                        "Расширение": item.extension,
                        "Файлов": item.file_count,
                        "Small files": item.small_files,
                        "Физический объём, ГБ": item.total_bytes / 1024**3,
                        "Доля объёма, %": item.share_percent,
                    }
                    for item in snapshot.extensions
                ],
                width="stretch",
                hide_index=True,
                height=config.display.table_height,
                column_config={
                    "Файлов": st.column_config.NumberColumn(format="%d"),
                    "Small files": st.column_config.NumberColumn(format="%d"),
                    "Физический объём, ГБ": st.column_config.NumberColumn(
                        format="%.3f"
                    ),
                    "Доля объёма, %": st.column_config.ProgressColumn(
                        format="%.2f%%", min_value=0, max_value=100
                    ),
                },
            )


def _render_dashboard(config: AppConfig) -> None:
    bucket = int(time.time() // config.display.refresh_seconds)
    try:
        with st.spinner("Чтение метаданных HDFS…"):
            snapshot = _cached_snapshot(
                config,
                bucket,
                st.session_state.refresh_nonce,
            )
    except (MonitorError, RuntimeError, FileNotFoundError, OSError) as error:
        st.error(str(error))
        st.info(
            "Проверьте config.toml, доступность команды hdfs и Excel-справочника."
        )
        return

    st.title(config.display.page_title)
    st.caption(
        f"Последнее сканирование: {snapshot.scanned_at:%d.%m.%Y %H:%M:%S %Z} · "
        f"корень: {snapshot.root}"
    )
    _render_occupancy(snapshot, config)
    _render_notifications(snapshot, config)
    st.subheader("Аналитика HDFS")
    _render_tables(snapshot, config)


def render_app() -> None:
    try:
        config = AppConfig.from_file()
    except Exception as error:
        st.set_page_config(page_title="HDFS Monitor", page_icon="◫", layout="wide")
        st.error(f"Ошибка конфигурации: {error}")
        st.stop()

    st.set_page_config(
        page_title=config.display.page_title,
        page_icon="◫",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.session_state.setdefault("refresh_nonce", 0)
    st.session_state.setdefault("dark_theme", config.display.default_theme == "dark")
    st.session_state.setdefault(
        "theme_selector", "Тёмная" if st.session_state.dark_theme else "Светлая"
    )
    apply_theme(st.session_state.dark_theme)
    _render_sidebar(config)

    @st.fragment(run_every=config.display.refresh_seconds)
    def dashboard_fragment() -> None:
        _render_dashboard(config)

    dashboard_fragment()
