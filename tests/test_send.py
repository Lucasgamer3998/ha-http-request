
import pytest
from homeassistant import config_entries
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "http_request"


async def _setup(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_config_flow(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] == "form"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] == "create_entry"
    assert hass.services.has_service(DOMAIN, "send")


async def test_get_json(hass, aioclient_mock):
    await _setup(hass)
    aioclient_mock.get("http://dev.local/api", json={"temp": 21.5})
    res = await hass.services.async_call(DOMAIN, "send",
        {"url": "http://dev.local/api", "params": {"a": 1}, "headers": {"X-Key": 5}},
        blocking=True, return_response=True)
    assert res["status"] == 200 and res["ok"]
    assert res["json"] == {"temp": 21.5}
    url, = [c[1] for c in aioclient_mock.mock_calls]
    assert str(url).startswith("http://dev.local/api")


async def test_post_json_body(hass, aioclient_mock):
    await _setup(hass)
    aioclient_mock.post("http://dev.local/set", text="done")
    res = await hass.services.async_call(DOMAIN, "send",
        {"url": "http://dev.local/set", "method": "post", "body": {"on": True}},
        blocking=True, return_response=True)
    assert res["content"] == "done" and res["json"] is None
    assert aioclient_mock.mock_calls[0][2] == {"on": True}


async def test_no_response_and_event(hass, aioclient_mock):
    await _setup(hass)
    events = []
    hass.bus.async_listen("http_request_response", lambda e: events.append(e))
    aioclient_mock.put("http://dev.local/x", status=204)
    await hass.services.async_call(DOMAIN, "send", {"url": "http://dev.local/x", "method": "PUT", "body": "raw"}, blocking=True)
    await hass.async_block_till_done()
    assert events[0].data["status"] == 204


async def test_fail_on_error(hass, aioclient_mock):
    await _setup(hass)
    aioclient_mock.get("http://dev.local/bad", status=500, text="boom")
    res = await hass.services.async_call(DOMAIN, "send", {"url": "http://dev.local/bad"}, blocking=True, return_response=True)
    assert res["status"] == 500 and not res["ok"]
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "send", {"url": "http://dev.local/bad", "fail_on_error": True}, blocking=True)


async def test_bad_url(hass):
    await _setup(hass)
    with pytest.raises(Exception):
        await hass.services.async_call(DOMAIN, "send", {"url": "not a url"}, blocking=True)
