"""Production reads settings from real environment variables only, never from a `.env` file (AC-4475)."""

from app import config


def _dotenv(tmp_path):
    path = tmp_path / ".env"
    path.write_text("GIT_HTTPS_TOKEN=from-the-file\nAPP_NAME=file-name\n")
    return path


def test_production_ignores_a_dotenv_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("GIT_HTTPS_TOKEN", raising=False)
    monkeypatch.setenv("APP_NAME", "env-name")
    loaded = config.Settings(_env_file=str(_dotenv(tmp_path)))
    assert loaded.git_https_token == ""            # only in the file: never used in production
    assert loaded.app_name == "env-name"           # real environment variables still work


def test_other_environments_still_read_the_dotenv_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("GIT_HTTPS_TOKEN", raising=False)
    monkeypatch.delenv("APP_NAME", raising=False)
    loaded = config.Settings(_env_file=str(_dotenv(tmp_path)))
    assert (loaded.git_https_token, loaded.app_name) == ("from-the-file", "file-name")


def test_the_ignored_file_is_reported_only_in_production(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_FILE", _dotenv(tmp_path))
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert config.ignored_env_file() == tmp_path / ".env"
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert config.ignored_env_file() is None
    monkeypatch.setenv("ENVIRONMENT", "production")
    (tmp_path / ".env").unlink()
    assert config.ignored_env_file() is None       # no file, nothing to report


def test_prod_is_production_too(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prod")                 # is_production accepts "prod" as well
    monkeypatch.delenv("GIT_HTTPS_TOKEN", raising=False)
    assert config.Settings(_env_file=str(_dotenv(tmp_path))).git_https_token == ""
