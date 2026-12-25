"""The 'Last HTTP status' sensor follows every request."""
import asyncio

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .test_send import DOMAIN, _setup


def _entity_id(hass):
    reg = er.async_get(hass)
    (entry,) = [e for e in reg.entities.values() if e.platform == DOMAIN]
    return entry.entity_id


@pytest.mark.parametrize(
    ("status", "category", "ok", "icon"),
    [
        (200, "success", True, "mdi:check-circle"),
        (301, "redirect", True, "mdi:arrow-right-circle"),
        (404, "client_error", False, "mdi:alert-circle"),
        (500, "server_error", False, "mdi:server-network-off"),
    ],
)
async def test_sensor_shows_status(hass, aioclient_mock, status, category, ok, icon):
    await _setup(hass)
    eid = _entity_id(hass)
    assert eid == "sensor.http_request_last_status"
    assert hass.states.get(eid).state == "unknown"

    aioclient_mock.get("http://dev.local/x", status=status)
    await hass.services.async_call(DOMAIN, "send", {"url": "http://dev.local/x"}, blocking=True)
    await hass.async_block_till_done()

    st = hass.states.get(eid)
    assert st.state == str(status)
    assert st.attributes["category"] == category
    assert st.attributes["ok"] is ok
    assert st.attributes["url"] == "http://dev.local/x"
    assert st.attributes["method"] == "GET"
    assert st.attributes["icon"] == icon


async def test_sensor_timeout(hass, aioclient_mock):
    await _setup(hass)
    eid = _entity_id(hass)
    aioclient_mock.get("http://dev.local/slow", exc=asyncio.TimeoutError())
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "send", {"url": "http://dev.local/slow"}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get(eid)
    assert st.state == "timeout"
    assert st.attributes["ok"] is False
    assert "timed out" in st.attributes["error"]


async def test_unload(hass):
    await _setup(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
