"""What must hold with both the 1.x and the 2.x MCP SDK, and what only 2.x can do (#847)."""

import asyncio
import json
import os
import sys

from mcp_client import SDK2, call_tool, connect, is_error
import pytest

from vixl import sdk_compat
from vixl.interfaces import mcp_http_app, mcp_server

needs_sdk2 = pytest.mark.skipif(not SDK2, reason="protocol 2026-07-28 needs the 2.x SDK")
CREATE = {"action": "create", "path": "a.vixl", "width": 40, "height": 30}


def text(result):
    return "".join(getattr(item, "text", "") for item in result.content)


def test_a_connection_keeps_its_active_document_between_calls(tmp_path):
    # 2.x builds a session object per request: keyed on that, the document would be forgotten after each call.
    server = mcp_server(workspace=tmp_path)

    async def scenario():
        async with connect(server) as client:
            await client.call_tool("vixl_document", CREATE)
            return await client.call_tool("vixl_document", {})

    result = asyncio.run(scenario())
    assert not is_error(result) and json.loads(text(result))["document"] == "a.vixl"


def test_an_unexpected_failure_tells_the_client_what_happened(tmp_path, monkeypatch):
    from vixl.interfaces import Session

    def broken(self, *args, **kwargs):
        raise TypeError("the detail a bug report needs")

    monkeypatch.setattr(Session, "apply_reviewed", broken)
    server = mcp_server(workspace=tmp_path)

    async def scenario():
        async with connect(server) as client:
            await client.call_tool("vixl_document", CREATE)
            return await client.call_tool("vixl_apply", {"operations": [{"type": "solid", "name": "a"}]})

    result = asyncio.run(scenario())
    assert is_error(result)
    assert text(result) == "Error executing tool vixl_apply: the detail a bug report needs"


def test_http_accepts_a_body_as_large_as_vixl_allows(tmp_path):
    # Current SDKs (1.30 and 2.x) have their own limit of 4 MiB, far below the largest inline asset.
    from starlette.testclient import TestClient

    message = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"},
        "_meta": {"padding": "x" * (6 * 1024 * 1024)}}}
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(mcp_http_app(mcp_server(workspace=tmp_path))) as client:
        assert client.post("/mcp", json=message, headers=headers).status_code == 200
    with TestClient(mcp_http_app(mcp_server(workspace=tmp_path), max_body_bytes=1024)) as client:
        refused = client.post("/mcp", json=message, headers=headers)
        assert refused.status_code == 413 and refused.json()["error"] == "resource_limit"


def test_http_sessions_outlast_a_pause_in_the_work(tmp_path):
    # Current SDKs end a session after 30 idle minutes, and the active document goes with it.
    server = mcp_server(workspace=tmp_path)
    mcp_http_app(server)
    assert getattr(server.session_manager, "session_idle_timeout", None) in (None, sdk_compat.SESSION_IDLE_SECONDS)


def test_wire_uses_the_protocol_names(tmp_path):
    server = mcp_server(workspace=tmp_path)
    listed = [sdk_compat.wire(tool) for tool in asyncio.run(server.list_tools())]
    assert all("properties" in tool["inputSchema"] and "input_schema" not in tool for tool in listed)
    created = asyncio.run(call_tool(server, "vixl_document", CREATE))
    assert sdk_compat.wire(created[0])["type"] == "text"


@needs_sdk2
def test_stdio_keeps_the_active_document_without_a_handshake(tmp_path):
    from mcp import Client, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=["-m", "vixl", "mcp", "--workspace", str(tmp_path)],
                                   env=os.environ.copy())

    async def scenario():
        async with Client(stdio_client(params), mode="2026-07-28") as client:
            await client.call_tool("vixl_document", CREATE)
            dry = await client.call_tool("vixl_document", {})
            seen = []

            async def progress(done, total, message):
                seen.append((done, total))

            operations = [{"type": "solid", "name": f"s{i}"} for i in range(5)]
            applied = await client.call_tool("vixl_apply", {"operations": operations}, progress_callback=progress)
            return dry, applied, seen

    dry, applied, seen = asyncio.run(scenario())
    assert not is_error(dry) and json.loads(text(dry))["document"] == "a.vixl"
    assert not is_error(applied), text(applied)
    assert seen[-1] == (5, 5)


@needs_sdk2
def test_stateless_requests_name_their_document_and_keep_their_proposals(tmp_path):
    # An in-process modern client is served like stateless HTTP: nothing connects one request to the next.
    from mcp import Client

    server = mcp_server(workspace=tmp_path)

    async def scenario():
        async with Client(server, mode="2026-07-28") as client:
            await client.call_tool("vixl_document", CREATE)
            unnamed = await client.call_tool("vixl_document", {})
            named = await client.call_tool("vixl_document", {"document": "a.vixl"})
            dry = await client.call_tool("vixl_apply", {
                "document": "a.vixl", "operations": [{"type": "solid", "name": "bg"}], "dry_run": True})
            proposal = json.loads(text(dry))["proposal_id"]
            applied = await client.call_tool("vixl_apply", {"document": "a.vixl", "options": {"proposal": proposal}})
            return unnamed, named, applied

    unnamed, named, applied = asyncio.run(scenario())
    assert is_error(unnamed) and "document_required" in text(unnamed) and "a.vixl" in text(unnamed)
    assert not is_error(named)
    assert not is_error(applied), text(applied)
