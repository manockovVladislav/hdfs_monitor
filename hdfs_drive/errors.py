"""Ожидаемые ошибки информационной системы."""


class MonitorError(RuntimeError):
    """Базовая ожидаемая ошибка мониторинга."""


class ConfigError(MonitorError):
    """Конфигурация отсутствует или некорректна."""


class UnsafePathError(ConfigError):
    """Корневой путь слишком широк или некорректен."""


class UserMappingError(MonitorError):
    """Excel-справочник нельзя прочитать однозначно."""
