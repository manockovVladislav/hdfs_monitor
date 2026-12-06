"""Строго read-only адаптер командной строки HDFS."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence


class HdfsClient:
    """Запускает только две разрешённые команды чтения HDFS."""

    def __init__(self, timeout: int = 300) -> None:
        self.timeout = timeout

    def _run(
        self, arguments: Sequence[str], *, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        command = tuple(map(str, arguments))
        allowed = command[:2] == ("-test", "-e") or command[:2] == ("-ls", "-R")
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
