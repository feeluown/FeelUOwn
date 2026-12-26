"""Observe Streamable HTTP activity without reading MCP messages."""

import asyncio
from collections import Counter
from collections.abc import Callable

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class MCPActivityMiddleware:
    """Distinguish open streams from clients that only use short requests."""

    def __init__(self, app: ASGIApp, notify: Callable[[str], None]):
        self.app = app
        self.notify = notify
        self._open: Counter[str | None] = Counter()
        self._recent: dict[str | None, asyncio.TimerHandle] = {}
        self._state = "idle"

    def _publish(self):
        state = "active" if self._open else "recent" if self._recent else "idle"
        if state != self._state:
            self._state = state
            self.notify(state)

    def _cancel_expiry(self, session_id):
        timer = self._recent.pop(session_id, None)
        if timer is not None:
            timer.cancel()

    def _forget(self, session_id):
        self._open.pop(session_id, None)
        self._cancel_expiry(session_id)
        self._publish()

    def _finish_request(self, session_id):
        # DELETE may have already closed this session while a stream drained.
        if session_id not in self._open:
            return
        self._open[session_id] -= 1
        if self._open[session_id]:
            return
        del self._open[session_id]
        self._recent[session_id] = asyncio.get_running_loop().call_later(
            60, self._forget, session_id
        )
        self._publish()

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            try:
                await self.app(scope, receive, send)
            finally:
                if scope["type"] == "lifespan":
                    for timer in self._recent.values():
                        timer.cancel()
                    self._recent.clear()
                    self._open.clear()
                    self._publish()
            return

        method = scope["method"]
        session_id = Headers(scope=scope).get("mcp-session-id")
        accepted = False

        async def observe(message: Message):
            nonlocal session_id, accepted
            if message["type"] == "http.response.start":
                status = message["status"]
                success = 200 <= status < 300
                if session_id and (status == 404 or (method == "DELETE" and success)):
                    self._forget(session_id)
                elif success and method in ("GET", "POST"):
                    # The first response assigns the ID. Stateless requests
                    # share a single activity marker and have no session ID.
                    headers = Headers(raw=message.get("headers", []))
                    session_id = headers.get("mcp-session-id", session_id)
                    accepted = True
                    self._open[session_id] += 1
                    self._cancel_expiry(session_id)
                    self._publish()
            await send(message)

        try:
            await self.app(scope, receive, observe)
        finally:
            if accepted:
                self._finish_request(session_id)
