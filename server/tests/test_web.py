from __future__ import annotations

import httpx
import pytest

from playground_core.tools.base import ToolScopeError
from playground_server.tools.web import check_host, host_allowed, web_tools


def _fetch(handler):  # type: ignore[no-untyped-def]
    spec = web_tools(lambda: ["example.com", "*.wikipedia.org"], transport=httpx.MockTransport(handler))[0]
    return spec.func


async def test_reads_title_and_text() -> None:
    fetch = _fetch(lambda r: httpx.Response(200, html="<html><title>Hi</title><body><p>Hello</p>"
                                                      "<script>x()</script></body></html>"))
    out = await fetch("https://example.com/")
    assert out["title"] == "Hi" and out["text"] == "Hi Hello"


async def test_a_redirect_to_another_domain_is_refused() -> None:
    fetch = _fetch(lambda r: httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"}))
    with pytest.raises(ToolScopeError, match="not an allowed domain"):
        await fetch("https://example.com/")


async def test_too_many_redirects() -> None:
    fetch = _fetch(lambda r: httpx.Response(302, headers={"location": "https://example.com/again"}))
    with pytest.raises(ToolScopeError, match="redirects"):
        await fetch("https://example.com/")


def test_hosts() -> None:
    assert host_allowed("en.wikipedia.org", ["*.wikipedia.org"])
    assert not host_allowed("evilwikipedia.org", ["*.wikipedia.org"])
    assert not host_allowed("example.com.evil.io", ["example.com"])
    for bad in ("127.0.0.1", "localhost", "169.254.169.254"):
        with pytest.raises(ToolScopeError):
            check_host(bad)
