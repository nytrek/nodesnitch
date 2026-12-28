"""The addresses that the panel uses to read what was seen."""

from __future__ import annotations

import ipaddress
import os
from typing import TYPE_CHECKING

from aiohttp import web

from . import __version__, report

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from . import Session

_REFUSED = (
    "This list has names of your folders and programs, so it only opens on the computer that runs ComfyUI."
    " To open it from other devices, start ComfyUI with the environment variable NODESNITCH_ALLOW_REMOTE=1."
)


def is_local(request: web.Request) -> bool:
    """Tell whether the request comes from this computer, and not through a proxy or from another website."""
    if any(name in request.headers for name in ("X-Forwarded-For", "Forwarded", "X-Real-IP")):
        return False
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        return False
    # A website can point its own name at 127.0.0.1 to get past the browser. Its name is still in the request.
    return _is_loopback(request.remote) and (request.url.host == "localhost" or _is_loopback(request.url.host))


def _is_loopback(address: str | None) -> bool:
    try:
        return ipaddress.ip_address(address or "").is_loopback
    except ValueError:
        return False


def add(routes: web.RouteTableDef, session: Session) -> None:
    """Add the addresses to ComfyUI's server."""

    def guarded(handler: Callable[[web.Request], Awaitable[web.Response]]) -> Callable[..., Awaitable[web.Response]]:
        async def check(request: web.Request) -> web.Response:
            if is_local(request) or os.environ.get("NODESNITCH_ALLOW_REMOTE") == "1":
                return await handler(request)
            return web.json_response({"error": _REFUSED}, status=403)

        return check

    @routes.get("/nodesnitch/state")
    @guarded
    async def state(_request: web.Request) -> web.Response:
        return web.json_response({"version": __version__, **report.for_panel(session)})

    @routes.get("/nodesnitch/report")
    @guarded
    async def markdown(_request: web.Request) -> web.Response:
        return web.Response(text=report.for_pasting(session, __version__), content_type="text/markdown")

    @routes.post("/nodesnitch/seen")
    @guarded
    async def seen(request: web.Request) -> web.Response:
        ids = (await request.json()).get("ids")
        session.ledger.mark_seen(None if ids is None else [int(number) for number in ids])
        return web.json_response({"ok": True})
