"""SECRETS_SOURCE=aws: settings named in AWS_SECRET_KEYS come from one AWS Secrets Manager secret (like Outreach's
secret.Init). A non-empty environment variable wins; failures stop a production start; values are never logged."""

import json
import logging
import sys
import types

import pytest

from app import aws_secrets
from app.config import Settings

CLEAR = ("SECRETS_SOURCE", "AWS_SECRET_ID", "AWS_SECRET_REGION", "AWS_SECRET_KEYS", "AWS_KEY", "AWS_SECRET",
         "BARK_API_KEY", "ENVIRONMENT")


@pytest.fixture
def env(monkeypatch):
    for name in CLEAR:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SECRETS_SOURCE", "aws")
    monkeypatch.setenv("AWS_SECRET_ID", "prod")
    monkeypatch.setenv("AWS_KEY", "AKIA-test")
    monkeypatch.setenv("AWS_SECRET", "aws-secret-test")
    return monkeypatch


@pytest.fixture
def fake_aws(monkeypatch):
    calls = []

    def read_keys(secret_id, region, wanted, *, access_key="", secret_key=""):
        calls.append((secret_id, region, set(wanted), access_key, secret_key))
        return {k: v for k, v in {"POST_CALL_INTERNAL_SECRET_KEY": "bark-from-aws"}.items() if k in wanted}

    monkeypatch.setattr(aws_secrets, "read_keys", read_keys)
    return calls


def load():
    return Settings(_env_file=None)


def test_off_by_default(monkeypatch, fake_aws):
    for name in CLEAR:
        monkeypatch.delenv(name, raising=False)
    assert load().bark_api_key == "" and fake_aws == []


def test_the_bark_key_comes_from_the_secret(env, fake_aws):
    assert load().bark_api_key == "bark-from-aws"
    assert fake_aws == [("prod", "us-east-1", {"POST_CALL_INTERNAL_SECRET_KEY"}, "AKIA-test", "aws-secret-test")]


def test_an_empty_environment_value_does_not_block_the_secret(env, fake_aws):
    env.setenv("BARK_API_KEY", "")  # e.g. a compose line left as ${BARK_API_KEY:-}
    assert load().bark_api_key == "bark-from-aws"


def test_a_real_environment_value_wins(env, fake_aws):
    env.setenv("BARK_API_KEY", "manual-override")
    assert load().bark_api_key == "manual-override" and fake_aws == []  # AWS is not even asked


def test_only_mapped_known_settings_are_asked_for(env, fake_aws):
    env.setenv("AWS_SECRET_KEYS", "bark_api_key=POST_CALL_INTERNAL_SECRET_KEY, not_a_setting=SECRET_KEY")
    load()
    assert fake_aws[0][2] == {"POST_CALL_INTERNAL_SECRET_KEY"}


def test_a_failure_leaves_it_empty_outside_production(env, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise aws_secrets.SecretUnavailable("AWS secret 'prod' in us-east-1 could not be read (AccessDeniedException)")

    monkeypatch.setattr(aws_secrets, "read_keys", broken)
    with caplog.at_level(logging.WARNING):
        assert load().bark_api_key == ""
    assert "AccessDeniedException" in caplog.text and "aws-secret-test" not in caplog.text


def test_a_failure_stops_a_production_start(env, monkeypatch):
    env.setenv("ENVIRONMENT", "production")
    monkeypatch.setattr(aws_secrets, "read_keys", lambda *a, **k: (_ for _ in ()).throw(aws_secrets.SecretUnavailable("no access")))
    with pytest.raises(RuntimeError, match="SECRETS_SOURCE=aws: no access"):
        load()


def test_production_also_loads_from_the_secret(env, fake_aws):
    env.setenv("ENVIRONMENT", "production")
    assert load().bark_api_key == "bark-from-aws"


def test_read_keys_returns_only_the_wanted_keys(monkeypatch):
    seen = {}

    class Client:
        def get_secret_value(self, SecretId):
            seen["id"] = SecretId
            return {"SecretString": json.dumps({"POST_CALL_INTERNAL_SECRET_KEY": "k1", "DB_PASSWD": "never", "OPENAI_API_KEY": "never"})}

    def client(service, **kwargs):
        seen.update(service=service, **kwargs)
        return Client()

    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=client))
    got = aws_secrets.read_keys("prod", "us-east-1", {"POST_CALL_INTERNAL_SECRET_KEY", "MISSING"}, access_key="a", secret_key="b")
    assert got == {"POST_CALL_INTERNAL_SECRET_KEY": "k1"}
    assert seen == {"id": "prod", "service": "secretsmanager", "region_name": "us-east-1", "aws_access_key_id": "a", "aws_secret_access_key": "b"}


def test_read_keys_errors_name_the_reason_not_a_value(monkeypatch):
    class Denied(Exception):
        response = {"Error": {"Code": "AccessDeniedException"}}

    def client(service, **kwargs):
        raise Denied("User arn:aws:iam::1:user/x is not authorized; secret material omitted")

    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=client))
    with pytest.raises(aws_secrets.SecretUnavailable) as err:
        aws_secrets.read_keys("prod", "us-east-1", {"X"})
    assert str(err.value) == "AWS secret 'prod' in us-east-1 could not be read (AccessDeniedException)"


def test_parse_mapping():
    assert aws_secrets.parse_mapping(" BARK_API_KEY = POST_CALL_INTERNAL_SECRET_KEY ,bad,=x,y=") == {"bark_api_key": "POST_CALL_INTERNAL_SECRET_KEY"}
