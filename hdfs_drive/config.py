"""Загрузка всех настроек приложения из TOML-файла."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - ветка для Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from .errors import ConfigError
from .utils import is_hdfs_subpath, validate_root_path


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True, slots=True)
class HdfsConfig:
    root: str
    hive_root: str
    command_timeout: int
    test_mode: bool


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    small_file_threshold_bytes: int
    replication_factor: int
    project_path_level: int
    folder_capacity_bytes: int | None
    age_buckets_days: tuple[int, ...]
    extension_top_n: int
    age_extensions_enabled: bool

    @property
    def small_file_threshold_mb(self) -> float:
        return self.small_file_threshold_bytes / 1024**2


@dataclass(frozen=True, slots=True)
class UsersConfig:
    excel_path: Path
    sheet_name: str
    id_column: str
    name_column: str
    header_row: int
    id_width: int


@dataclass(frozen=True, slots=True)
class DisplayConfig:
    page_title: str
    refresh_seconds: int
    default_theme: str
    table_height: int


@dataclass(frozen=True, slots=True)
class AlertsConfig:
    enabled: bool
    small_files_count: int
    unknown_users_count: int


@dataclass(frozen=True, slots=True)
class AppConfig:
    hdfs: HdfsConfig
    analysis: AnalysisConfig
    users: UsersConfig
    display: DisplayConfig
    alerts: AlertsConfig
    source_path: Path

    @classmethod
    def from_file(cls, path: str | Path = DEFAULT_CONFIG_PATH) -> "AppConfig":
        config_path = Path(path).expanduser().resolve()
        try:
            with config_path.open("rb") as stream:
                raw = tomllib.load(stream)
        except FileNotFoundError as error:
            raise ConfigError(
                f"Файл конфигурации не найден: {config_path}"
            ) from error
        except tomllib.TOMLDecodeError as error:
            raise ConfigError(f"Ошибка TOML в {config_path}: {error}") from error

        hdfs = _section(raw, "hdfs")
        analysis = _section(raw, "analysis")
        users = _section(raw, "users")
        display = _section(raw, "display")
        alerts = _section(raw, "alerts")

        root = validate_root_path(_text(hdfs, "root"))
        hive_root = validate_root_path(_optional_text(hdfs, "hive_root", root))
        if not is_hdfs_subpath(hive_root, root):
            raise ConfigError("hdfs.hive_root должен находиться внутри hdfs.root")
        timeout = _positive_int(hdfs, "command_timeout")
        test_mode = _bool(hdfs, "test_mode")

        threshold_mb = _positive_number(analysis, "small_file_threshold_mb")
        replication_factor = _positive_int(analysis, "replication_factor")
        project_level = _positive_int(analysis, "project_path_level")
        capacity_gb = _non_negative_number(analysis, "folder_capacity_gb")
        capacity_bytes = int(capacity_gb * 1024**3) if capacity_gb else None

        excel_value = _text(users, "excel_path")
        excel_path = Path(excel_value).expanduser()
        if not excel_path.is_absolute():
            excel_path = (config_path.parent / excel_path).resolve()

        default_theme = _text(display, "default_theme").lower()
        if default_theme not in {"light", "dark"}:
            raise ConfigError("display.default_theme должен быть light или dark")

        return cls(
            hdfs=HdfsConfig(root, hive_root, timeout, test_mode),
            analysis=AnalysisConfig(
                small_file_threshold_bytes=int(threshold_mb * 1024**2),
                replication_factor=replication_factor,
                project_path_level=project_level,
                folder_capacity_bytes=capacity_bytes,
                age_buckets_days=_positive_int_list(
                    analysis, "age_buckets_days"
                ),
                extension_top_n=_positive_int(analysis, "extension_top_n"),
                age_extensions_enabled=_optional_bool(
                    analysis, "age_extensions_enabled", True
                ),
            ),
            users=UsersConfig(
                excel_path=excel_path,
                sheet_name=_text(users, "sheet_name"),
                id_column=_text(users, "id_column"),
                name_column=_text(users, "name_column"),
                header_row=_positive_int(users, "header_row"),
                id_width=_non_negative_int(users, "id_width"),
            ),
            display=DisplayConfig(
                page_title=_text(display, "page_title"),
                refresh_seconds=_positive_int(display, "refresh_seconds"),
                default_theme=default_theme,
                table_height=_positive_int(display, "table_height"),
            ),
            alerts=AlertsConfig(
                enabled=_bool(alerts, "enabled"),
                small_files_count=_positive_int(
                    alerts, "small_files_count"
                ),
                unknown_users_count=_non_negative_int(
                    alerts, "unknown_users_count"
                ),
            ),
            source_path=config_path,
        )


def _section(raw: dict[str, Any], name: str) -> dict[str, Any]:
    value = raw.get(name)
    if not isinstance(value, dict):
        raise ConfigError(f"В конфиге отсутствует секция [{name}]")
    return value


def _text(section: dict[str, Any], key: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(
            f"Параметр {key} должен быть непустой строкой"
        )
    return value.strip()


def _optional_text(section: dict[str, Any], key: str, default: str) -> str:
    if key not in section:
        return default
    return _text(section, key)


def _bool(section: dict[str, Any], key: str) -> bool:
    value = section.get(key)
    if not isinstance(value, bool):
        raise ConfigError(f"Параметр {key} должен быть true или false")
    return value


def _optional_bool(section: dict[str, Any], key: str, default: bool) -> bool:
    if key not in section:
        return default
    return _bool(section, key)


def _positive_int(section: dict[str, Any], key: str) -> int:
    value = section.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ConfigError(
            f"Параметр {key} должен быть целым числом больше нуля"
        )
    return value


def _non_negative_int(section: dict[str, Any], key: str) -> int:
    value = section.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ConfigError(
            f"Параметр {key} должен быть целым числом не меньше нуля"
        )
    return value


def _positive_number(section: dict[str, Any], key: str) -> float:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ConfigError(
            f"Параметр {key} должен быть числом больше нуля"
        )
    return float(value)


def _non_negative_number(section: dict[str, Any], key: str) -> float:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ConfigError(
            f"Параметр {key} должен быть числом не меньше нуля"
        )
    return float(value)


def _positive_int_list(section: dict[str, Any], key: str) -> tuple[int, ...]:
    value = section.get(key)
    if (
        not isinstance(value, list)
        or not value
        or any(
            not isinstance(item, int) or isinstance(item, bool) or item <= 0
            for item in value
        )
    ):
        raise ConfigError(
            f"Параметр {key} должен быть непустым списком целых чисел"
        )
    result = tuple(sorted(set(value)))
    if len(result) != len(value):
        raise ConfigError(f"Параметр {key} не должен содержать повторы")
    return result
