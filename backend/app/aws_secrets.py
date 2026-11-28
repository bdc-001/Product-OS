"""Read a few keys from one AWS Secrets Manager secret (SECRETS_SOURCE=aws).

The operator's shared secret (for example `prod`) holds service keys such as
Bark's API key (`POST_CALL_INTERNAL_SECRET_KEY`). Only the keys a caller asks for are returned; the rest of
the secret is dropped at once. Values are never logged.
"""

from __future__ import annotations

import json


class SecretUnavailable(RuntimeError):
    """The secret could not be read; the message names the reason, never a value."""


def read_keys(secret_id: str, region: str, wanted: set[str], *, access_key: str = "", secret_key: str = "") -> dict[str, str]:
    """{key: value} for the keys in `wanted` that the secret has (string, number or boolean values)."""
    try:
        import boto3

        kwargs = {"region_name": region}
        if access_key and secret_key:
            kwargs.update(aws_access_key_id=access_key, aws_secret_access_key=secret_key)
        raw = boto3.client("secretsmanager", **kwargs).get_secret_value(SecretId=secret_id).get("SecretString") or "{}"
        data = json.loads(raw)
    except Exception as exc:  # boto3 errors, network, permissions, bad JSON
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", "") if hasattr(exc, "response") else ""
        raise SecretUnavailable(f"AWS secret {secret_id!r} in {region} could not be read ({code or type(exc).__name__})") from None
    if not isinstance(data, dict):
        raise SecretUnavailable(f"AWS secret {secret_id!r} is not a JSON object")
    return {key: str(data[key]) for key in wanted if key in data and isinstance(data[key], (str, int, float, bool))}


def parse_mapping(text: str) -> dict[str, str]:
    """AWS_SECRET_KEYS: "<setting>=<secret key>,..." -> {setting: secret key} (settings in lowercase)."""
    out: dict[str, str] = {}
    for item in (text or "").split(","):
        name, sep, key = item.strip().partition("=")
        if sep and name.strip() and key.strip():
            out[name.strip().lower()] = key.strip()
    return out
