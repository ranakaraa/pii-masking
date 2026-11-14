import json
import logging
import sys

from app.logging_config import JsonFormatter


def make_record(exc_info=None, **extra):
    record = logging.LogRecord("worker", logging.INFO, __file__, 1, "job processed", (), exc_info)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_formatter_outputs_json_with_extra_fields():
    data = json.loads(JsonFormatter().format(make_record(job_id="abc", attempts=1)))
    assert data["msg"] == "job processed"
    assert data["level"] == "INFO"
    assert data["logger"] == "worker"
    assert data["job_id"] == "abc"
    assert data["attempts"] == 1
    assert "ts" in data


def test_formatter_output_is_a_single_line():
    assert "\n" not in JsonFormatter().format(make_record())


def test_formatter_includes_exception_on_one_line():
    try:
        raise ValueError("boom")
    except ValueError:
        line = JsonFormatter().format(make_record(exc_info=sys.exc_info()))
    assert "\n" not in line
    assert "ValueError" in json.loads(line)["exc"]