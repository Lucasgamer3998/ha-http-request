"""HTTP Request: send HTTP requests from automations and scripts."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, EVENT_RESPONSE, MAX_BODY_BYTES, METHODS, SERVICE_SEND

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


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
            raise HomeAssistantError(
                f"{method} {url} timed out after {data['timeout']} s"
            ) from err
        except aiohttp.ClientError as err:
            raise HomeAssistantError(f"{method} {url} failed: {err}") from err

        _LOGGER.debug("%s %s -> %s", method, url, result["status"])
        hass.bus.async_fire(
            EVENT_RESPONSE,
            {"method": method, "url": url, "status": result["status"],
             "ok": result["ok"], "content": text[:2000]},
            context=call.context,
        )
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


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Nothing to set up per entry; the action lives in async_setup."""
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return True
