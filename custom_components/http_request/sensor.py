"""Sensor showing the status code of the latest HTTP request."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, EVENT_RESPONSE

ICONS = {
    "success": "mdi:check-circle",
    "redirect": "mdi:arrow-right-circle",
    "client_error": "mdi:alert-circle",
    "server_error": "mdi:server-network-off",
    "timeout": "mdi:timer-alert",
    "connection_error": "mdi:lan-disconnect",
}
ATTRS = ("ok", "category", "reason", "method", "url", "error", "last_request")


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([LastStatusSensor(entry)])


class LastStatusSensor(RestoreEntity, SensorEntity):
    """State = HTTP status code (200, 404, ...) or timeout / connection_error."""

    _attr_has_entity_name = True
    _attr_translation_key = "last_status"
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}_last_status"
        # Fixed, language-independent entity id (suggestion; users can rename).
        self.entity_id = "sensor.http_request_last_status"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="HTTP Request",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._value: int | str | None = None
        self._attrs: dict[str, Any] = {}

    @property
    def native_value(self) -> int | str | None:
        return self._value

    @property
    def icon(self) -> str:
        return ICONS.get(self._attrs.get("category"), "mdi:web")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None and last.state not in (
            "unknown", "unavailable",
        ):
            self._value = int(last.state) if last.state.isdigit() else last.state
            self._attrs = {k: last.attributes.get(k) for k in ATTRS}
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_RESPONSE, self._handle_response)
        )

    @callback
    def _handle_response(self, event: Event) -> None:
        d = event.data
        self._value = d["status"] if d.get("status") is not None else d.get("category")
        self._attrs = {
            "ok": d.get("ok"),
            "category": d.get("category"),
            "reason": d.get("reason"),
            "method": d.get("method"),
            "url": d.get("url"),
            "error": d.get("error"),
            "last_request": dt_util.utcnow().isoformat(),
        }
        self.async_write_ha_state()
