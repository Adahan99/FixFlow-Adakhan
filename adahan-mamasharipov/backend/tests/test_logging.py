import json
import logging

from app.core.logging import JsonFormatter, redact_text, redact_value, request_id_ctx


def _format(record_msg, **extra):
    record = logging.LogRecord("t", logging.INFO, __file__, 1, record_msg, (), None)
    for k, v in extra.items():
        setattr(record, k, v)
    return json.loads(JsonFormatter().format(record))


def test_json_log_contains_request_id_from_context():
    token = request_id_ctx.set("req-123456789")
    try:
        out = _format("hello")
    finally:
        request_id_ctx.reset(token)
    assert out["request_id"] == "req-123456789"
    assert out["message"] == "hello" and out["level"] == "INFO"


def test_secrets_are_redacted_in_messages_and_extra_fields():
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdefghijk"
    out = _format(
        f"login failed password=hunter2 Authorization: Bearer {jwt} token: abc123",
        password="hunter2",
        payload={"user": "a", "access_token": "xyz", "nested": {"SECRET_KEY": "k"}},
    )
    dumped = json.dumps(out)
    for leaked in ("hunter2", jwt, "abc123", '"xyz"', '"k"'):
        assert leaked not in dumped
    assert out["password"] == "[REDACTED]"
    assert out["payload"]["user"] == "a"


def test_redact_helpers_keep_harmless_text():
    assert redact_text("request completed in 5ms") == "request completed in 5ms"
    assert redact_value({"title": "Broken pipe"}) == {"title": "Broken pipe"}
