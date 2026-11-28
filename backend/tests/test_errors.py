from app.errors import describe_error, error_detail


def test_error_detail_removes_credentials_and_keeps_the_cause():
    exc = RuntimeError(
        "POST https://user:p4ss@api.example.com/v1?api_key=abc123&page=2 failed:\n  401 for Bearer abc.def "
        "sk-123456789012 ATATT3xFfGF0Jabcdefgh AIzaSyA1234567890abcdefghij ghp_" + "a" * 30
        + " glpat-abcdefghijkl xoxb-1234567890-abc password=hunter2 client_secret=s3cr3t")
    text = error_detail(exc)
    assert text.startswith("POST https://api.example.com/v1?api_key=[redacted]&page=2 failed: 401 for [redacted]")
    for secret in ("p4ss", "abc123", "abc.def", "sk-1234", "ATATT", "AIzaSy", "ghp_", "glpat-", "xoxb-", "hunter2", "s3cr3t"):
        assert secret not in text, secret
    assert "\n" not in text


def test_error_detail_is_short_and_never_empty():
    assert len(error_detail(ValueError("x" * 5000))) == 300
    assert error_detail(RuntimeError()) == "RuntimeError"
    # People get the polished message; the raw form is for logs and the team's alert only.
    from app.errors import raw_error
    from app.failures import PLATFORM_MESSAGE

    assert describe_error(KeyError("feature_id")) == PLATFORM_MESSAGE
    assert raw_error(KeyError("feature_id")) == "KeyError: 'feature_id'"


def test_connection_test_errors_never_show_credentials():
    from app.connections import registry

    @registry._guard
    def failing(values):
        raise RuntimeError("Connection to https://bob:hunter2@jira.example.com failed with Bearer abc.def")
    result = failing({})
    assert result.ok is False
    assert result.message == "Connection to https://jira.example.com failed with [redacted]"
