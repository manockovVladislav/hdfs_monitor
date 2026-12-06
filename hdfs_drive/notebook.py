"""Запуск Streamlit-предпросмотра из Jupyter."""

from __future__ import annotations

import html
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from IPython.display import HTML, display

from .config import AppConfig


_PROCESS: subprocess.Popen[str] | None = None
_LOG_FILE = None
_PORT: int | None = None


def _free_port(start: int = 8501, attempts: int = 50) -> int:
    for port in range(start, start + attempts):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("Не найден свободный порт для Streamlit")


def _wait_until_ready(port: int, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}/_stcore/health"
    while time.monotonic() < deadline:
        if _PROCESS is not None and _PROCESS.poll() is not None:
            raise RuntimeError("Streamlit завершился во время запуска")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.25)
    raise TimeoutError("Streamlit не успел запуститься за 20 секунд")


def launch_preview() -> str:
    global _PROCESS, _LOG_FILE, _PORT

    project_root = Path(__file__).resolve().parent.parent
    config = AppConfig.from_file(project_root / "config.toml")
    if _PROCESS is None or _PROCESS.poll() is not None:
        _PORT = _free_port()
        log_path = Path("/tmp") / f"hdfs_monitor_streamlit_{_PORT}.log"
        _LOG_FILE = log_path.open("w", encoding="utf-8")
        _PROCESS = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(project_root / "app.py"),
                "--server.address=0.0.0.0",
                f"--server.port={_PORT}",
                "--server.headless=true",
                "--browser.gatherUsageStats=false",
            ],
            cwd=project_root,
            stdout=_LOG_FILE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    assert _PORT is not None
    _wait_until_ready(_PORT)
    prefix = os.environ.get("JUPYTERHUB_SERVICE_PREFIX", "").rstrip("/")
    public_url = f"{prefix}/proxy/{_PORT}/" if prefix else f"http://127.0.0.1:{_PORT}/"
    mode = "демо" if config.hdfs.test_mode else "HDFS"
    display(
        HTML(
            f'<b>HDFS Monitor ({mode})</b> · <a href="{html.escape(public_url)}" '
            'target="_blank" rel="noopener noreferrer">открыть интерфейс</a>'
        )
    )
    return public_url
