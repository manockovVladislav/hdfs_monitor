"""Строго read-only адаптер командной строки HDFS."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence


class HdfsClient:
    """Запускает только разрешённые read-only команды HDFS."""

    def __init__(self, timeout: int = 300) -> None:
        self.timeout = timeout

    def _run(
        self, arguments: Sequence[str], *, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        command = tuple(map(str, arguments))
        allowed = len(command) == 3 and command[:2] in {
            ("-test", "-e"),
            ("-ls", "-R"),
            ("-du", "-s"),
        }
        if not allowed:
            raise ValueError(
                "Команда не входит в read-only allowlist мониторинга"
            )
        result = subprocess.run(
            ["hdfs", "dfs", *command],
            capture_output=True,
            text=True,
            timeout=self.timeout,
            check=False,
        )
        if check and result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip())
        return result

    def exists(self, path: str) -> bool:
        return self._run(["-test", "-e", path], check=False).returncode == 0

    def list_recursive(self, path: str) -> str:
        return self._run(["-ls", "-R", path]).stdout

    def folder_size(self, path: str) -> int:
        output = self._run(["-du", "-s", path]).stdout
        for line in output.splitlines():
            parts = line.split()
            if not parts:
                continue
            try:
                return max(int(parts[0]), 0)
            except ValueError:
                continue
        raise RuntimeError(f"Не удалось прочитать размер HDFS-папки: {path}")
