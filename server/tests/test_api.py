from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import TOKEN
from fastapi.testclient import TestClient

from playground_server.app import ServerContext, create_app

AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(ctx: ServerContext) -> TestClient:
    return TestClient(create_app(ctx), base_url="http://127.0.0.1:9999")


def test_token_is_required(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 401
    assert client.get("/api/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
    body = client.get("/api/health", headers=AUTH).json()
    assert body["ok"] and body["versions"]["tooljigi"] == "1.0.0"


def test_foreign_origin_and_host_are_refused(client: TestClient, ctx: ServerContext) -> None:
    assert client.get("/api/health", headers={**AUTH, "Origin": "https://evil.example"}).status_code == 403
    other = TestClient(create_app(ctx), base_url="http://evil.example")
    assert other.get("/api/health", headers=AUTH).status_code == 403
    ok = client.get("/api/health", headers={**AUTH, "Origin": "tauri://localhost"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "tauri://localhost"


def test_preflight(client: TestClient) -> None:
    res = client.options("/api/health", headers={"Origin": "http://tauri.localhost",
                                                 "Access-Control-Request-Method": "GET",
                                                 "Access-Control-Request-Headers": "authorization"})
    assert res.status_code == 200


def test_manual_run_and_check(client: TestClient) -> None:
    res = client.post("/api/manual-run", headers=AUTH,
                      json={"person_id": "intern", "tool": "delete_file", "args": {"path": "회의록.txt"}}).json()
    assert res == {"ran": False, "verdict": "deny", "reason": "no_rule", "gate": "rbac",
                   "request_id": res["request_id"]}
    check = client.post("/api/check", headers=AUTH,
                        json={"person_id": "staff", "tool": "write_file", "args": {"path": "a.txt", "content": "x"}})
    body = check.json()
    assert body["verdict"] == "modify" and body["args"]["content"].endswith("AI가 작성")
    assert [t["gate"] for t in body["trail"]][:2] == ["kill_switch", "rbac"]
    bad = client.post("/api/manual-run", headers=AUTH, json={"person_id": "lead", "tool": "read_file",
                                                             "args": {"nope": 1}})
    assert bad.status_code in (200, 400)


def test_errors_have_one_shape(client: TestClient) -> None:
    res = client.post("/api/manual-run", headers=AUTH, content=b"not json")
    assert res.status_code == 400 and res.json()["error"]["code"] == "bad_json"
    res = client.get("/api/policy/versions/999", headers=AUTH)
    assert res.status_code == 404 and "error" in res.json()


def test_api_key_is_never_returned(client: TestClient) -> None:
    res = client.put("/api/settings/api-key", headers=AUTH, json={"provider": "openai", "key": "sk-proj-SECRETSECRET123"})
    text = res.text
    assert "SECRETSECRET" not in text
    assert res.json()["keys"]["openai"] == {"set": True, "hint": "sk-p…"}
    assert "SECRETSECRET" not in client.get("/api/settings", headers=AUTH).text


def test_policy_put_and_matrix(client: TestClient) -> None:
    policy = client.get("/api/policy", headers=AUTH).json()
    assert "[rbac" in policy["toml"]
    p = policy["policy"]
    p["roles"][0]["allow"].append("write_file")
    res = client.put("/api/policy", headers=AUTH, json={"policy": p, "_note": "interns write"})
    assert res.status_code == 200
    matrix = client.get("/api/policy/matrix", headers=AUTH).json()
    intern = next(r for r in matrix["rows"] if r["person"]["id"] == "intern")
    assert intern["cells"]["write_file"]["verdict"] == "modify"
    assert client.get("/api/policy/versions", headers=AUTH).json()["versions"][0]["note"] == "interns write"


def test_tool_patch(client: TestClient) -> None:
    client.patch("/api/tools/fetch_url", headers=AUTH, json={"enabled": False})
    tools = {t["name"]: t for t in client.get("/api/tools", headers=AUTH).json()["tools"]}
    assert tools["fetch_url"]["denied_for_everyone"]


def test_people_crud(client: TestClient) -> None:
    new = {"id": "temp", "name": "임시", "roles": ["viewer"]}
    assert client.post("/api/people", headers=AUTH, json=new).status_code == 200
    assert client.post("/api/people", headers=AUTH, json=new).status_code == 409
    assert client.post("/api/people", headers=AUTH, json={**new, "id": "x2", "roles": ["god"]}).status_code == 400
    overview = client.get("/api/people/temp/overview", headers=AUTH).json()
    assert "read_file" in overview["visible_tools"] and "write_file" not in overview["visible_tools"]
    assert client.delete("/api/people/temp", headers=AUTH).json() == {"deleted": True}


def test_kill_switch_and_audit(client: TestClient) -> None:
    client.post("/api/manual-run", headers=AUTH, json={"person_id": "lead", "tool": "list_files", "args": {}})
    assert client.put("/api/kill-switch", headers=AUTH, json={"on": True}).json() == {"on": True}
    res = client.post("/api/manual-run", headers=AUTH, json={"person_id": "lead", "tool": "list_files", "args": {}})
    assert res.json()["gate"] == "kill_switch"
    client.put("/api/kill-switch", headers=AUTH, json={"on": False})
    verify = client.post("/api/audit/verify", headers=AUTH).json()
    assert verify["ok"] and verify["records"] > 0
    assert client.post("/api/audit/tamper-demo", headers=AUTH).json()["ok"] is False
    assert client.post("/api/audit/verify", headers=AUTH).json()["ok"]  # the original is untouched
    records = client.get("/api/audit?tool=list_files", headers=AUTH).json()["records"]
    assert records


def test_chat_without_key(client: TestClient, ctx: ServerContext) -> None:
    ctx.settings.delete_api_key("anthropic")
    res = client.post("/api/chat", headers=AUTH, json={"person_id": "lead", "message": "hi"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "no_api_key"


def test_diagnostics_bundle(client: TestClient, ctx: ServerContext) -> None:
    import zipfile

    path = client.post("/api/diagnostics/bundle", headers=AUTH, json={}).json()["path"]
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        assert "versions.json" in names and "policy/tooljigi.toml" in names
        assert not any(n.startswith("audit/") for n in names)
        assert "sk-ant-test" not in json.dumps([zf.read(n).decode("utf-8", "replace") for n in names])


def test_event_stream(ctx: ServerContext) -> None:
    """A real server: the stream sends the state, then events as they happen."""
    import socket
    import threading
    import time

    import httpx
    import uvicorn

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(ctx), log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        seen: list[str] = []
        with httpx.stream("GET", f"http://127.0.0.1:{port}/api/events", headers=AUTH, timeout=10) as res:
            for line in res.iter_lines():
                seen.append(line)
                if line.startswith("event: state"):
                    ctx.rt.bus.emit("SYS", "test", "hello stream")
                if "hello stream" in line:
                    break
        assert "event: state" in seen and any("hello stream" in line for line in seen)
    finally:
        server.should_exit = True
        thread.join(5)


def test_model_list_includes_old_models(client: TestClient, ctx: ServerContext) -> None:
    import httpx

    def provider(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "sk-ant-test-0123456789abcdef"
        return httpx.Response(200, json={"data": [
            {"id": "claude-3-haiku-20240307", "display_name": "Claude Haiku 3", "created_at": "2024-03-07T00:00:00Z",
             "lifecycle": "deprecated"},
            {"id": "claude-sonnet-5-5", "display_name": "Claude Sonnet 5.5", "created_at": "2026-05-01T00:00:00Z",
             "lifecycle": "active"},
        ]})

    ctx.model_transport = httpx.MockTransport(provider)
    body = client.get("/api/settings/models/anthropic", headers=AUTH).json()
    assert body["source"] == "live"
    assert [m["id"] for m in body["models"]] == ["claude-sonnet-5-5", "claude-3-haiku-20240307"]
    assert body["models"][1]["deprecated"] is True
    assert all(m["tools"] is True for m in body["models"])  # every Claude API model calls tools
    assert client.put("/api/settings", headers=AUTH, json={"model": "claude-3-haiku-20240307"}).json()["model"] == \
        "claude-3-haiku-20240307"

    ctx.model_transport = httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "bad key"}))
    body = client.get("/api/settings/models/anthropic", headers=AUTH).json()
    assert body["source"] == "fallback" and "sk-ant-test" not in body["error"]


def test_openai_list_keeps_chat_models_only() -> None:
    from playground_server.model_list import _openai

    found = _openai({"data": [{"id": i, "created": n} for n, i in enumerate(
        ["gpt-4o-mini", "text-embedding-3-small", "gpt-4o-realtime-preview", "o3-mini", "whisper-1", "gpt-3.5-turbo"])]})
    assert [m["id"] for m in found] == ["gpt-3.5-turbo", "o3-mini", "gpt-4o-mini"]


def test_tool_support_comes_from_the_docs_list() -> None:
    from playground_server.model_list import supports_tools

    assert supports_tools("openai", "gpt-6-astra") is True
    assert supports_tools("openai", "gpt-5.4-2026-03-05") is True  # a dated snapshot of a listed model
    assert supports_tools("openai", "gpt-5.4-nano") is None  # not "gpt-5.4": unknown
    assert supports_tools("openai", "o1-mini") is None
    assert supports_tools("google", "gemma-3-27b-it") is None
    assert supports_tools("anthropic", "claude-3-haiku-20240307") is True


def test_without_a_key_the_documented_list_is_shown(client: TestClient, ctx: ServerContext) -> None:
    ctx.settings.delete_api_key("openai")
    body = client.get("/api/settings/models/openai", headers=AUTH).json()
    assert body["source"] == "fallback" and len(body["models"]) >= 15
    assert all(m["tools"] for m in body["models"])
    ctx.settings.delete_api_key("anthropic")
    claude = client.get("/api/settings/models/anthropic", headers=AUTH).json()["models"]
    assert len(claude) >= 15


def test_choose_my_own_folder(client: TestClient, ctx: ServerContext, tmp_path: Path) -> None:
    mine = tmp_path / "my-project"
    mine.mkdir()
    (mine / "README.md").write_text("# my project", encoding="utf-8")
    res = client.put("/api/settings", headers=AUTH, json={"workspace_folder": str(mine)})
    assert res.status_code == 200 and res.json()["workspace_read_only"] is True
    assert [f["name"] for f in client.get("/api/workspace", headers=AUTH).json()["files"]] == ["README.md"]
    run = client.post("/api/manual-run", headers=AUTH, json={"person_id": "lead", "tool": "read_file",
                                                              "args": {"path": "README.md"}}).json()
    assert run["result"]["content"] == "# my project"
    write = client.post("/api/manual-run", headers=AUTH, json={"person_id": "lead", "tool": "write_file",
                                                                "args": {"path": "x.md", "content": "x"}}).json()
    assert "read-only" in write["refused_by_tool"] and not (mine / "x.md").exists()
    assert client.post("/api/workspace/reset", headers=AUTH).status_code == 409

    bad = client.put("/api/settings", headers=AUTH, json={"workspace_folder": str(tmp_path / "nope")})
    assert bad.status_code == 400 and client.get("/api/settings", headers=AUTH).json()["workspace_folder"] == str(mine)
    assert client.put("/api/settings", headers=AUTH, json={"workspace_folder": ""}).status_code == 200
    assert client.get("/api/health", headers=AUTH).json()["workspace_demo"] is True


def test_the_model_is_told_which_folder_it_works_in() -> None:
    from playground_server.agent import workspace_note

    assert "practice" in workspace_note({"root": "D:/demo", "demo": True, "read_only": False})
    mine = workspace_note({"root": "D:/mine", "demo": False, "read_only": True})
    assert "D:/mine" in mine and "user's own" in mine and "read-only" in mine
