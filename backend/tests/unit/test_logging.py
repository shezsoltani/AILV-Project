import os
import re
import subprocess
import sys

import pytest

# Eigener Prozess, weil die Einrichtung für den ganzen Prozess gilt und pytest eigene Handler setzt.
SCRIPT = """
import logging
from uvicorn import Config
from app.server import LOG_CONFIG

Config("app.main:app", log_config=LOG_CONFIG)
logging.getLogger("app.services.job_runner").info("Info der App")
logging.getLogger("uvicorn.error").info("Info von Uvicorn")
logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:1", "GET", "/health", "1.1", 200)
try:
    raise ValueError("Ursache")
except ValueError:
    logging.getLogger("app.services.job_runner").exception("Job 42 failed")
"""


def _log_output(level: str) -> str:
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        env={**os.environ, "LOG_LEVEL": level}, capture_output=True, text=True, check=True,
    )
    return result.stderr


def test_app_and_uvicorn_share_one_format():
    lines = _log_output("INFO").splitlines()

    timestamp = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}"
    assert re.fullmatch(rf"{timestamp} INFO app\.services\.job_runner: Info der App", lines[0])
    assert re.fullmatch(rf"{timestamp} INFO uvicorn\.error: Info von Uvicorn", lines[1])
    assert re.fullmatch(rf'{timestamp} INFO uvicorn\.access: 127\.0\.0\.1:1 - "GET /health HTTP/1\.1" 200', lines[2])
    assert re.fullmatch(rf"{timestamp} ERROR app\.services\.job_runner: Job 42 failed", lines[3])
    assert lines[4] == "Traceback (most recent call last):"
    assert lines[-1] == "ValueError: Ursache"


def test_warning_level_hides_info_messages():
    output = _log_output("WARNING")

    assert "INFO" not in output
    assert "Job 42 failed" in output


def test_invalid_level_stops_the_start_with_a_clear_message():
    with pytest.raises(subprocess.CalledProcessError) as error:
        _log_output("laut")

    assert error.value.stderr.splitlines()[-1].startswith("RuntimeError: LOG_LEVEL must be one of")
