"""HTTP Request: send HTTP requests from automations and scripts."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, EVENT_RESPONSE, MAX_BODY_BYTES, METHODS, SERVICE_SEND

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]


def _str_dict(value: Any) -> dict[str, str]:
    """Accept None/empty or a mapping; turn every value into a string."""
    if value in (None, "", {}):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError as err:
            raise vol.Invalid("must be a mapping or a JSON object") from err
    if not isinstance(value, dict):
        raise vol.Invalid("must be a mapping")
    return {str(k): "" if v is None else str(v) for k, v in value.items()}


SEND_SCHEMA = vol.Schema(
    {
        vol.Required("url"): vol.Url(),
        vol.Optional("method", default="GET"): vol.All(
            cv.string, vol.Upper, vol.In(METHODS)
        ),
        vol.Optional("headers", default=dict): _str_dict,
        vol.Optional("params", default=dict): _str_dict,
        vol.Optional("body"): vol.Any(None, str, dict, list, int, float, bool),
        vol.Optional("content_type"): cv.string,
        vol.Optional("username"): cv.string,
        vol.Optional("password"): cv.string,
        vol.Optional("timeout", default=10): vol.All(
            vol.Coerce(float), vol.Range(min=1, max=300)
        ),
        vol.Optional("verify_ssl", default=True): cv.boolean,
        vol.Optional("fail_on_error", default=False): cv.boolean,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the http_request.send action."""

    async def async_send(call: ServiceCall) -> ServiceResponse:
        data = call.data
        method: str = data["method"]
        url: str = data["url"]
        headers = dict(data["headers"])
        body = data.get("body")

        kwargs: dict[str, Any] = {
            "headers": headers,
            "params": data["params"] or None,
            "timeout": aiohttp.ClientTimeout(total=data["timeout"]),
        }
        if body is not None and body != "":
            if isinstance(body, (dict, list)):
                kwargs["json"] = body
            else:
                kwargs["data"] = str(body).encode()
        if data.get("content_type"):
            headers["Content-Type"] = data["content_type"]
        if data.get("username"):
            kwargs["auth"] = aiohttp.BasicAuth(
                data["username"], data.get("password", "")
            )

        session = async_get_clientsession(hass, verify_ssl=data["verify_ssl"])
        try:
            async with session.request(method, url, **kwargs) as resp:
                raw = (await resp.read())[:MAX_BODY_BYTES]
                charset = getattr(resp, "charset", None) or "utf-8"
                text = raw.decode(charset, errors="replace")
                status = resp.status
                parsed: Any = None
                if text:
                    try:
                        parsed = json.loads(text)
                    except ValueError:
                        parsed = None
                result: dict[str, Any] = {
                    "status": status,
                    "ok": status < 400,
                    "reason": getattr(resp, "reason", None),
                    "url": str(resp.url),
                    "headers": dict(resp.headers),
                    "content": text,
                    "json": parsed,
                }
        except asyncio.TimeoutError as err:
            msg = f"{method} {url} timed out after {data['timeout']} s"
            _fire(hass, call, method, url, None, "timeout", msg)
            raise HomeAssistantError(msg) from err
        except aiohttp.ClientError as err:
            msg = f"{method} {url} failed: {err}"
            _fire(hass, call, method, url, None, "connection_error", msg)
            raise HomeAssistantError(msg) from err

        _LOGGER.debug("%s %s -> %s", method, url, result["status"])
        _fire(hass, call, method, url, result, None, None)
        if data["fail_on_error"] and not result["ok"]:
            raise HomeAssistantError(
                f"{method} {url} returned HTTP {result['status']}: {text[:200]}"
            )
        return result if call.return_response else None

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND,
        async_send,
        schema=SEND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


def status_category(status: int | None) -> str:
    """Group an HTTP status code: success, redirect, client_error, server_error."""
    if status is None:
        return "unknown"
    if status < 300:
        return "success"
    if status < 400:
        return "redirect"
    if status < 500:
        return "client_error"
    return "server_error"


@callback
def _fire(
    hass: HomeAssistant,
    call: ServiceCall,
    method: str,
    url: str,
    result: dict[str, Any] | None,
    error_kind: str | None,
    error: str | None,
) -> None:
    """Fire http_request_response for every request, also failed ones."""
    if result is not None:
        status = result["status"]
        payload = {
            "status": status,
            "ok": result["ok"],
            "reason": result["reason"],
            "category": status_category(status),
            "content": result["content"][:2000],
            "error": None,
        }
    else:
        payload = {
            "status": None,
            "ok": False,
            "reason": None,
            "category": error_kind,
            "content": None,
            "error": error,
        }
    hass.bus.async_fire(
        EVENT_RESPONSE,
        {"method": method, "url": url, **payload},
        context=call.context,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the status sensor; the action itself lives in async_setup."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
