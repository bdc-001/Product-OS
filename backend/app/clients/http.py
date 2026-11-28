from __future__ import annotations

import ssl

import truststore

truststore.inject_into_ssl()

import httpx

_SSL: ssl.SSLContext | None = None


def ssl_context() -> ssl.SSLContext:
    """Verify certs via the OS trust store. Ignore peers that skip TLS close_notify.

    Python 3.13+ / OpenSSL 3 treat a sudden EOF as fatal. Zoho Cliq (and some CDNs)
    close that way; the handshake was still valid.
    """
    ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    if hasattr(ssl, "OP_IGNORE_UNEXPECTED_EOF"):
        ctx.options |= ssl.OP_IGNORE_UNEXPECTED_EOF
    return ctx


def _verify() -> ssl.SSLContext:
    global _SSL
    if _SSL is None:
        _SSL = ssl_context()
    return _SSL


def client(**kwargs) -> httpx.Client:
    kwargs.setdefault("timeout", 45)
    kwargs.setdefault("verify", _verify())
    kwargs.setdefault("http2", False)
    return httpx.Client(**kwargs)


def get(url: str, **kwargs):
    kwargs.setdefault("timeout", 45)
    kwargs.setdefault("verify", _verify())
    return httpx.get(url, **kwargs)


def post(url: str, **kwargs):
    kwargs.setdefault("timeout", 45)
    kwargs.setdefault("verify", _verify())
    return httpx.post(url, **kwargs)


# Fetching URLs that users, third parties or the model supply (competitor pages, provider file links).
# Such a URL can point at the server's own network: cloud metadata (169.254.169.254), the database or
# the API container. `open_public` only connects to public addresses, pins the address it checked so a
# second DNS answer cannot swap in a private one, and re-checks every redirect hop.

import ipaddress
import socket
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import urljoin, urlparse

MAX_PUBLIC_REDIRECTS = 4


class UnsafeURL(ValueError):
    """The URL is not a public http(s) address."""


def _public_address(host: str, port: int) -> str:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeURL(f"{host} could not be resolved.") from exc
    chosen = ""
    for info in infos:
        address = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        mapped = getattr(address, "ipv4_mapped", None)
        if not (mapped or address).is_global:
            raise UnsafeURL(f"{host} points to a private or internal address.")
        chosen = chosen or str(address)
    if not chosen:
        raise UnsafeURL(f"{host} could not be resolved.")
    return chosen


def check_public_url(url: str) -> tuple[str, str, int]:
    """(host, address, port) for a public http(s) URL, or UnsafeURL."""
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafeURL("Only http:// and https:// links can be fetched.")
    if parsed.username or parsed.password:
        raise UnsafeURL("Links with a username or password can't be fetched.")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise UnsafeURL("The link has an invalid port.") from exc
    return parsed.hostname, _public_address(parsed.hostname, port), port


@contextmanager
def open_public(url: str, *, headers: dict | None = None, timeout: float = 15) -> Iterator[httpx.Response]:
    """Stream GET a public URL, following redirects only to other public URLs."""
    current = url
    for _ in range(MAX_PUBLIC_REDIRECTS + 1):
        host, address, port = check_public_url(current)
        parsed = urlparse(current)
        literal = f"[{address}]" if ":" in address else address
        target = parsed._replace(netloc=f"{literal}:{port}").geturl()
        request_headers = {**(headers or {}), "Host": parsed.netloc.rsplit("@", 1)[-1]}
        with httpx.Client(verify=_verify(), timeout=timeout, follow_redirects=False) as session:
            request = session.build_request("GET", target, headers=request_headers, extensions={"sni_hostname": host})
            response = session.send(request, stream=True)
            try:
                if response.is_redirect and response.headers.get("location"):
                    current = urljoin(current, response.headers["location"])
                    continue
                yield response
                return
            finally:
                response.close()
    raise UnsafeURL("The link redirected too many times.")


@dataclass
class PublicResponse:
    status_code: int
    headers: httpx.Headers
    content: bytes
    encoding: str
    truncated: bool

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding or "utf-8", errors="replace")

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=None, response=None)  # type: ignore[arg-type]


def fetch_public(url: str, *, headers: dict | None = None, timeout: float = 15, max_bytes: int = 2_000_000) -> PublicResponse:
    """GET a public URL into memory, keeping at most `max_bytes` of the body."""
    with open_public(url, headers=headers, timeout=timeout) as response:
        body = bytearray()
        truncated = False
        for chunk in response.iter_bytes(1 << 16):
            body.extend(chunk)
            if len(body) >= max_bytes:
                truncated = True
                break
        return PublicResponse(response.status_code, response.headers, bytes(body[:max_bytes]), response.encoding or "utf-8", truncated)
