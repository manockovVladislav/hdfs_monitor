"""Чтение и проверка Excel-справочника пользователей."""

from __future__ import annotations

from typing import Any

from openpyxl import load_workbook

from .config import UsersConfig
from .errors import UserMappingError


def normalize_user_id(value: Any, width: int = 0) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        text = str(value)
    elif isinstance(value, int):
        text = str(value)
    elif isinstance(value, float) and value.is_integer():
        text = str(int(value))
    else:
        text = str(value).strip()
    return text.zfill(width) if width and text.isdigit() else text


def load_user_directory(config: UsersConfig) -> dict[str, str]:
    if not config.excel_path.is_file():
        raise UserMappingError(f"Excel-справочник не найден: {config.excel_path}")

    try:
        workbook = load_workbook(config.excel_path, read_only=True, data_only=True)
    except Exception as error:
        raise UserMappingError(f"Не удалось открыть Excel: {error}") from error

    try:
        if config.sheet_name not in workbook.sheetnames:
            raise UserMappingError(
                f"В Excel нет листа «{config.sheet_name}». Доступны: "
                + ", ".join(workbook.sheetnames)
            )
        sheet = workbook[config.sheet_name]
        header_values = next(
            sheet.iter_rows(
                min_row=config.header_row,
                max_row=config.header_row,
                values_only=True,
            ),
            (),
        )
        headers = {
            str(value).strip(): index
            for index, value in enumerate(header_values)
            if value is not None
        }
        missing = [
            column
            for column in (config.id_column, config.name_column)
            if column not in headers
        ]
        if missing:
            raise UserMappingError(
                "В Excel отсутствуют колонки: " + ", ".join(missing)
            )

        id_index = headers[config.id_column]
        name_index = headers[config.name_column]
        result: dict[str, str] = {}
        for row in sheet.iter_rows(min_row=config.header_row + 1, values_only=True):
            owner_id = normalize_user_id(
                row[id_index] if id_index < len(row) else None,
                config.id_width,
            )
            name_value = row[name_index] if name_index < len(row) else None
            user_name = "" if name_value is None else str(name_value).strip()
            if not owner_id or not user_name:
                continue
            previous = result.get(owner_id)
            if previous is not None and previous != user_name:
                raise UserMappingError(
                    f"ID {owner_id} встречается с разными именами: "
                    f"«{previous}» и «{user_name}»"
                )
            result[owner_id] = user_name
        return result
    finally:
        workbook.close()
