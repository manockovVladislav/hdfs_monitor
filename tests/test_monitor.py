from __future__ import annotations

import subprocess
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from openpyxl import Workbook

from hdfs_drive.analytics import aggregate_records
from hdfs_drive.client import HdfsClient
from hdfs_drive.config import AppConfig, UsersConfig
from hdfs_drive.models import FileRecord
from hdfs_drive.storage import HdfsScanner, parse_hdfs_listing
from hdfs_drive.ui import _style_project_row, _user_rows
from hdfs_drive.users import load_user_directory


ROOT = "hdfs://cluster/team/warehouse"


def load_config() -> AppConfig:
    return AppConfig.from_file(Path(__file__).resolve().parent.parent / "config.toml")


class FakeClient:
    def __init__(self, output: str = "", folder_size: int = 0) -> None:
        self.output = output
        self.size = folder_size
        self.calls: list[tuple[str, str]] = []

    def exists(self, path: str) -> bool:
        self.calls.append(("exists", path))
        return True

    def list_recursive(self, path: str) -> str:
        self.calls.append(("list_recursive", path))
        return self.output

    def folder_size(self, path: str) -> int:
        self.calls.append(("folder_size", path))
        return self.size


class HdfsReadOnlyTests(unittest.TestCase):
    def test_client_rejects_commands_outside_read_only_allowlist(self) -> None:
        client = HdfsClient()
        with self.assertRaises(ValueError):
            client._run(["-rm", f"{ROOT}/file.csv"])
        with self.assertRaises(ValueError):
            client._run(["-mkdir", f"{ROOT}/new"])

    def test_scanner_only_checks_and_lists(self) -> None:
        config = load_config()
        client = FakeClient()
        scanner = HdfsScanner(config, client)  # type: ignore[arg-type]
        self.assertTrue(scanner.is_available())
        scan = scanner.scan()
        self.assertEqual(scan.records, [])
        self.assertEqual(scan.folder_size_bytes, 0)
        self.assertEqual(
            client.calls,
            [
                ("exists", config.hdfs.root),
                ("list_recursive", config.hdfs.hive_root),
                ("folder_size", config.hdfs.root),
            ],
        )

    def test_scanner_uses_common_folder_for_size_and_hive_for_listing(self) -> None:
        config = load_config()
        common_root = "hdfs://cluster/team/common"
        hive_root = f"{common_root}/hive"
        config = replace(
            config,
            hdfs=replace(config.hdfs, root=common_root, hive_root=hive_root),
        )
        output = (
            f"-rw-r--r--   2 u001 group 42 2026-12-01 12:01 "
            f"{hive_root}/alpha/a.csv"
        )
        client = FakeClient(output, folder_size=1_000)
        scanner = HdfsScanner(config, client)  # type: ignore[arg-type]

        self.assertTrue(scanner.is_available())
        scan = scanner.scan()

        self.assertEqual(scan.folder_size_bytes, 1_000)
        self.assertEqual(len(scan.records), 1)
        self.assertEqual(scan.records[0].project, "alpha")
        self.assertEqual(
            client.calls,
            [
                ("exists", common_root),
                ("exists", hive_root),
                ("list_recursive", hive_root),
                ("folder_size", common_root),
            ],
        )


class ListingTests(unittest.TestCase):
    def test_recursive_listing_extracts_owner_project_and_size(self) -> None:
        output = "\n".join(
            [
                f"drwxr-xr-x   - hdfs group 0 2026-12-01 12:00 {ROOT}/alpha",
                f"-rw-r--r--   3 u001 group 42 2026-12-01 12:01 {ROOT}/alpha/a.csv",
                f"-rw-r--r--   3 u002 group 99 2026-12-01 12:02 {ROOT}/root.csv",
            ]
        )
        records = parse_hdfs_listing(output, ROOT, 1)
        self.assertEqual(len(records), 2)
        self.assertEqual(
            (records[0].owner_id, records[0].project, records[0].size_bytes),
            ("u001", "alpha", 42),
        )
        self.assertEqual(records[0].modified_at, datetime(2026, 12, 1, 12, 1))
        self.assertEqual(records[1].project, "(корень)")


class AnalyticsTests(unittest.TestCase):
    def test_aggregates_users_projects_and_unknown_ids(self) -> None:
        config = load_config()
        threshold = config.analysis.small_file_threshold_bytes
        records = [
            FileRecord(f"{ROOT}/alpha/a", "u001", "alpha", threshold - 1),
            FileRecord(f"{ROOT}/alpha/b", "u001", "alpha", threshold),
            FileRecord(f"{ROOT}/beta/c", "u404", "beta", 1),
        ]
        result = aggregate_records(records, config, {"u001": "Анна"})
        self.assertEqual(result.small_files, 2)
        self.assertEqual(
            result.total_bytes, sum(item.size_bytes for item in records) * 2
        )
        self.assertEqual(result.unknown_users, ("u404",))
        self.assertEqual(result.users[0].small_files, 1)
        self.assertAlmostEqual(sum(item.share_percent for item in result.projects), 100.0)
        self.assertAlmostEqual(
            sum(item.small_share_percent for item in result.projects), 100.0
        )
        alpha = next(item for item in result.projects if item.project == "alpha")
        self.assertEqual(alpha.owner_ids, ("u001",))
        self.assertEqual(alpha.owner_names, ("Анна",))
        self.assertEqual(alpha.total_bytes, (threshold - 1 + threshold) * 2)

    def test_aggregates_file_age_and_extensions(self) -> None:
        config = load_config()
        config = replace(
            config,
            analysis=replace(config.analysis, age_extensions_enabled=True),
        )
        records = [
            FileRecord(
                f"{ROOT}/alpha/old.csv",
                "u001",
                "alpha",
                10,
                datetime.now() - timedelta(days=400),
            ),
            FileRecord(
                f"{ROOT}/alpha/unknown.parquet",
                "u001",
                "alpha",
                20,
                None,
            ),
            FileRecord(
                f"{ROOT}/alpha/no-extension",
                "u001",
                "alpha",
                30,
                datetime.now(),
            ),
        ]
        result = aggregate_records(records, config, {"u001": "Анна"})
        self.assertEqual(result.ages[-2].file_count, 1)
        self.assertEqual(result.ages[-1].file_count, 1)
        self.assertEqual(result.files_without_date, 1)
        self.assertEqual(len(result.file_ages), 3)
        self.assertEqual(result.file_ages[0].project, "alpha")
        self.assertEqual(result.file_ages[0].user_name, "Анна")
        self.assertEqual(result.file_ages[-1].age_days, None)
        self.assertEqual(
            {item.extension for item in result.extensions},
            {".csv", ".parquet", "(без расширения)"},
        )

    def test_skips_age_and_extension_work_when_disabled(self) -> None:
        config = load_config()
        self.assertFalse(config.analysis.age_extensions_enabled)
        records = [
            FileRecord(
                f"{ROOT}/alpha/a.csv",
                "u001",
                "alpha",
                10,
                datetime.now() - timedelta(days=400),
            )
        ]

        result = aggregate_records(records, config, {"u001": "Анна"})

        self.assertEqual(result.file_ages, ())
        self.assertEqual(result.ages, ())
        self.assertEqual(result.extensions, ())
        self.assertEqual(result.files_without_date, 0)

    def test_common_folder_size_does_not_change_hive_project_shares(self) -> None:
        config = load_config()
        records = [
            FileRecord(f"{ROOT}/alpha/a", "u001", "alpha", 10),
            FileRecord(f"{ROOT}/beta/b", "u001", "beta", 30),
        ]

        result = aggregate_records(
            records,
            config,
            {"u001": "Анна"},
            folder_size_bytes=1_000,
        )

        self.assertEqual(result.total_bytes, 2_000)
        alpha = next(item for item in result.projects if item.project == "alpha")
        beta = next(item for item in result.projects if item.project == "beta")
        self.assertAlmostEqual(alpha.share_percent, 25.0)
        self.assertAlmostEqual(beta.share_percent, 75.0)


class UiTableTests(unittest.TestCase):
    def test_user_share_is_share_of_all_small_files(self) -> None:
        config = load_config()
        records = [
            FileRecord(f"{ROOT}/alpha/a", "u001", "alpha", 1),
            FileRecord(f"{ROOT}/alpha/b", "u001", "alpha", 1),
            FileRecord(f"{ROOT}/beta/c", "u002", "beta", 1),
        ]
        snapshot = aggregate_records(
            records, config, {"u001": "Анна", "u002": "Иван"}
        )
        rows = _user_rows(snapshot.users, "", snapshot.small_files)
        anna = next(row for row in rows if row["HDFS ID"] == "u001")
        self.assertAlmostEqual(anna["Доля всех small files, %"], 200 / 3)

    def test_project_file_count_colors_use_strict_limits(self) -> None:
        def style(file_count: int) -> str:
            row = pd.Series({"Проект": "alpha", "Всего файлов": file_count})
            return _style_project_row(row)[0]

        self.assertEqual(style(1_000), "")
        self.assertIn("#fff3cd", style(1_001))
        self.assertIn("#fff3cd", style(5_000))
        self.assertIn("#f8d7da", style(5_001))


class ExcelMappingTests(unittest.TestCase):
    def test_reads_configured_columns_and_normalizes_numeric_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "users.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Users"
            sheet.append(["user_id", "full_name"])
            sheet.append([17, "Иван Петров"])
            workbook.save(path)
            workbook.close()

            config = UsersConfig(path, "Users", "user_id", "full_name", 1, 4)
            self.assertEqual(load_user_directory(config), {"0017": "Иван Петров"})


if __name__ == "__main__":
    unittest.main()
