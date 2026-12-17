"""fetch_url: GET a public web page (AI-Docs/02-tools.md D).

tool-args checks the first URL (scheme, allowed domains). The tool checks again on its own,
at every redirect hop: the host must still be allowed, and the address it connected to must
be public (no loopback, private, link-local or metadata addresses, even through DNS).
"""

from __future__ import annotations

import fnmatch
import html
import ipaddress
import re
import socket
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from playground_core.tools.base import ToolScopeError, ToolSpec

MAX_BYTES = 1024 * 1024
MAX_TEXT = 4096
MAX_REDIRECTS = 3
TIMEOUT = 5.0
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_DROP = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def host_allowed(host: str, patterns: list[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == p or (fnmatch.fnmatchcase(host, p) and p.startswith("*.")) for p in (x.lower() for x in patterns))


def _public(ip: str) -> bool:
    address = ipaddress.ip_address(ip)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_global and not address.is_multicast


def check_host(host: str) -> None:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ToolScopeError("IP addresses are not allowed; use a domain name")
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        raise ToolScopeError(f"cannot resolve {host}") from None
    for info in infos:
        if not _public(str(info[4][0])):
            raise ToolScopeError(f"{host} points to a private or local address")


def page_text(body: str) -> tuple[str, str]:
    title_match = _TITLE.search(body)
    title = html.unescape(_SPACE.sub(" ", title_match.group(1))).strip() if title_match else ""
    text = html.unescape(_SPACE.sub(" ", _TAG.sub(" ", _DROP.sub(" ", body)))).strip()
    return title[:200], text[:MAX_TEXT]


def web_tools(allowed_domains: Callable[[], list[str]],
              transport: httpx.AsyncBaseTransport | None = None) -> list[ToolSpec]:
    async def fetch_url(url: str) -> dict[str, Any]:
        """GET a web page and return its title and the start of its text."""
        current = url
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False, transport=transport,
                                     headers={"User-Agent": "tooljigi-playground/0.1"}) as client:
            for hop in range(MAX_REDIRECTS + 1):
                parts = urlsplit(current)
                if parts.scheme not in ("https", "http") or not parts.hostname:
                    raise ToolScopeError("only http(s) URLs")
                if parts.username or parts.password:
                    raise ToolScopeError("URLs with a user name or password are not allowed")
                if not host_allowed(parts.hostname, allowed_domains()):
                    raise ToolScopeError(f"{parts.hostname} is not an allowed domain" + (" (redirect)" if hop else ""))
                if transport is None:
                    check_host(parts.hostname)
                async with client.stream("GET", current) as response:
                    peer = _peer(response)
                    if peer is not None and not _public(peer):
                        raise ToolScopeError("connected to a private or local address")
                    if response.is_redirect:
                        location = response.headers.get("location", "")
                        current = urljoin(current, location)
                        continue
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_BYTES:
                            chunks.append(chunk[: MAX_BYTES - (size - len(chunk))])
                            break
                        chunks.append(chunk)
                    body = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
                    kind = response.headers.get("content-type", "")
                    title, text = page_text(body) if "html" in kind or not kind else ("", body[:MAX_TEXT])
                    return {"url": current, "status": response.status_code, "content_type": kind.split(";")[0],
                            "title": title, "text": text, "truncated": size > MAX_BYTES or len(text) >= MAX_TEXT}
        raise ToolScopeError(f"more than {MAX_REDIRECTS} redirects")

    return [
        ToolSpec("fetch_url", fetch_url, "Fetch a web page (GET) and return its title and text. Allowed sites only.",
                 "웹 페이지 가져오기", "web", "read",
                 "GET만, 5초, 1MB, 리다이렉트 3회·매번 도메인과 접속 주소 재검사, 사설·로컬 주소 거절",
                 "tool-args SSRF 차단: 169.254.169.254, localhost, 10.x 거부 / 도메인 허용 목록", is_async=True),
    ]


def _peer(response: httpx.Response) -> str | None:
    stream = response.extensions.get("network_stream")
    if stream is None:
        return None
    try:
        addr = stream.get_extra_info("server_addr")
    except Exception:
        return None
    return str(addr[0]) if addr else None
