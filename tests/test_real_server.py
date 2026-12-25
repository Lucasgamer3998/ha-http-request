"""End-to-end against a real local aiohttp server (no mocks)."""
from aiohttp import web

from .test_send import DOMAIN, _setup


async def test_real_roundtrip(hass, socket_enabled):
    seen = {}

    async def handler(request):
        seen["method"] = request.method
        seen["auth"] = request.headers.get("Authorization")
        seen["q"] = dict(request.query)
        seen["body"] = await request.json()
        return web.json_response({"received": True}, status=201)

    app = web.Application()
    app.router.add_route("*", "/hook", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        await _setup(hass)
        res = await hass.services.async_call(
            DOMAIN, "send",
            {"url": f"http://127.0.0.1:{port}/hook", "method": "POST",
             "headers": {"Authorization": "Bearer t0k"}, "params": {"room": "stue"},
             "body": {"light": "on"}},
            blocking=True, return_response=True)
    finally:
        await runner.cleanup()
    assert res["status"] == 201 and res["ok"] and res["reason"] == "Created"
    assert res["json"] == {"received": True}
    assert seen == {"method": "POST", "auth": "Bearer t0k", "q": {"room": "stue"}, "body": {"light": "on"}}
