import asyncio

import httpx
import pytest

from feeluown import mcpserver
from feeluown.server.mcp_activity import MCPActivityMiddleware


@pytest.mark.asyncio
async def test_activity_tracks_accepted_mcp_sessions(mocker, app_mock):
    states = []
    app_mock.mcp_activity_changed.emit = states.append
    mocker.patch.object(mcpserver, "get_app", return_value=app_mock)
    api = mcpserver.mcp.streamable_http_app()
    headers = {"Accept": "application/json, text/event-stream"}
    initialize = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    async with api.router.lifespan_context(api), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api),
        base_url="http://127.0.0.1:23335",
        headers=headers,
    ) as client:
        assert not states
        bad = await client.post("/mcp", headers={"mcp-session-id": "unknown"})
        assert bad.status_code == 404
        assert not states

        first = await client.post("/mcp", json=initialize)
        assert states == ["active", "recent"]
        second = await client.post("/mcp", json=initialize)
        for response in (first, second):
            closed = await client.delete(
                "/mcp", headers={"mcp-session-id": response.headers["mcp-session-id"]}
            )
            assert closed.is_success
            assert states[-1] == ("recent" if response is first else "idle")


@pytest.mark.asyncio
async def test_stream_survives_concurrent_requests_and_session_close():
    opened, release = asyncio.Event(), asyncio.Event()
    states = []

    async def handler(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        if scope["method"] == "GET":
            opened.set()
            await release.wait()

    async def send(message):
        pass

    middleware = MCPActivityMiddleware(handler, states.append)

    async def request(method):
        scope = {
            "type": "http", "method": method, "headers": [(b"mcp-session-id", b"a")]
        }
        await middleware(scope, None, send)

    stream = asyncio.create_task(request("GET"))
    await asyncio.wait_for(opened.wait(), 1)
    await request("POST")
    assert states == ["active"]
    await request("DELETE")
    release.set()
    await stream
    assert states == ["active", "idle"]


@pytest.mark.asyncio
async def test_short_request_expires_and_shutdown_cancels_timers(mocker):
    states = []

    async def handler(scope, receive, send):
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": []})

    middleware = MCPActivityMiddleware(handler, states.append)
    loop = asyncio.get_running_loop()
    call_later = mocker.patch.object(loop, "call_later")
    scope = {"type": "http", "method": "POST", "headers": []}
    await middleware(scope, None, mocker.AsyncMock())
    assert states == ["active", "recent"]
    delay, expire, key = call_later.call_args.args
    assert delay == 60
    expire(key)
    assert states[-1] == "idle"

    await middleware(scope, None, mocker.AsyncMock())
    await middleware({"type": "lifespan"}, None, None)
    call_later.return_value.cancel.assert_called()
    assert states[-1] == "idle"
