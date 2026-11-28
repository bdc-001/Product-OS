import io
import logging
from dataclasses import replace

import pytest

from app import context
from app.logging_setup import configure_logging


@pytest.fixture
def console():
    """The real console handler, writing into a buffer instead of stderr; removed afterwards."""
    root = logging.getLogger()
    handler = configure_logging()
    buffer = io.StringIO()
    previous = handler.setStream(buffer)
    yield buffer
    handler.setStream(previous)
    root.removeHandler(handler)
    assert not any(getattr(h, "_console", False) for h in root.handlers)


def test_app_errors_reach_the_console_with_traceback(console):
    # jobs.RunLogHandler already sits on the root logger (it disables Python's last-resort output).
    from app.services import jobs  # noqa: F401
    log = logging.getLogger("app.services.marketing_manager")
    try:
        raise ValueError("PMM claims need exact supporting evidence quotes")
    except ValueError:
        log.exception("PMM campaign 7 failed at decision")
    err = console.getvalue()
    assert "ERROR app.services.marketing_manager: PMM campaign 7 failed at decision" in err
    assert "Traceback (most recent call last)" in err and "ValueError: PMM claims need exact" in err


def test_console_is_set_up_once_and_quiets_per_request_http_lines(console):
    root = logging.getLogger()
    assert configure_logging() is configure_logging()  # idempotent across API, worker and CLI start-up
    assert sum(1 for h in root.handlers if getattr(h, "_console", False)) == 1
    logging.getLogger("httpx").info("HTTP Request: POST https://api.openai.com/v1/chat/completions 200")
    logging.getLogger("httpx").warning("HTTP retry after 429")
    logging.getLogger("app.pipelines.worker").info("run worker started")
    err = console.getvalue()
    assert "HTTP Request: POST" not in err
    assert "HTTP retry after 429" in err and "run worker started" in err


def test_run_log_keeps_the_end_of_the_traceback(workspace_context):
    from app.services import jobs
    log = logging.getLogger("app.services.marketing_manager")
    with context.use(replace(workspace_context, run_id=987654)):
        try:
            raise RuntimeError("Drive quota exceeded " + "x" * 5000)
        except RuntimeError:
            log.exception("PMM campaign 3 failed at formats")
    lines = jobs._drain_logs(987654)
    message = next(line["message"] for line in lines if line["level"] == "error")
    assert message.startswith("PMM campaign 3 failed at formats\n")
    assert "RuntimeError: Drive quota exceeded" in message  # the cause survives a huge exception message
    assert "test_run_log_keeps_the_end_of_the_traceback" in message  # and so does the failing frame
    assert len(message) <= 1000 + 1 + jobs.TRACE_CHARS


def test_api_start_up_turns_on_console_logging():
    from fastapi.testclient import TestClient
    from app.main import app
    root = logging.getLogger()
    with TestClient(app):
        handlers = [h for h in root.handlers if getattr(h, "_console", False)]
        assert len(handlers) == 1
    for handler in handlers:
        root.removeHandler(handler)
