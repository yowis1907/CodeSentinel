import json
import logging

from app.core.logging import REDACTED, JsonFormatter, redact


def test_redact_masks_sensitive_keys_recursively() -> None:
    data = {
        "user_id": "u1",
        "password": "hunter2",
        "nested": {"api_key": "k", "Authorization": "Bearer x", "ok": 1},
        "items": [{"session_token": "t"}],
    }
    result = redact(data)
    assert result["user_id"] == "u1"
    assert result["password"] == REDACTED
    assert result["nested"] == {"api_key": REDACTED, "Authorization": REDACTED, "ok": 1}
    assert result["items"] == [{"session_token": REDACTED}]


def test_json_formatter_redacts_extra_fields() -> None:
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "hello", None, None)
    record.password = "hunter2"
    record.user_id = "u1"
    out = json.loads(JsonFormatter().format(record))
    assert out["msg"] == "hello"
    assert out["password"] == REDACTED
    assert out["user_id"] == "u1"
    assert "hunter2" not in json.dumps(out)
