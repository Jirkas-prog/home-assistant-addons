"""Validate the local app endpoint and read its limited telemetry response."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import ACTIONS, PORT, STATUSES, SWITCHES


class CannotConnect(Exception):
    """The local service could not provide valid telemetry."""


class InvalidAuth(Exception):
    """The service rejected the pairing token."""


class WrongInstance(Exception):
    """The service identity differs from the paired instance."""


def valid_host(host: object) -> bool:
    """Only allow the Supervisor DNS name of a local or repository install."""
    return isinstance(host, str) and bool(re.fullmatch(r"(?:[a-f0-9]{8}|local)-ha-restic", host))


def valid_hex(value: object, size: int) -> bool:
    """Validate an exact lowercase hexadecimal identifier."""
    return isinstance(value, str) and len(value) == size and bool(re.fullmatch("[a-f0-9]+", value))


def parse_response(payload: Any, instance: str | None) -> dict[str, Any]:
    """Reject malformed snapshots and convert timestamps ahead of entity updates."""
    if not isinstance(payload, dict) or not valid_hex(payload.get("instance"), 32):
        raise CannotConnect
    if instance is not None and payload["instance"] != instance:
        raise WrongInstance
    version = payload.get("version")
    values = payload.get("state")
    if not isinstance(version, str) or not version or not isinstance(values, dict):
        raise CannotConnect
    if values.get("status") not in STATUSES or values.get("action") not in ACTIONS:
        raise CannotConnect
    if not all(isinstance(values.get(key), bool) for key in SWITCHES):
        raise CannotConnect
    for key in ("source_count", "target_count"):
        if type(values.get(key)) is not int or values[key] < 0:
            raise CannotConnect
    if "progress" not in values or "last_success" not in values:
        raise CannotConnect
    progress = values["progress"]
    if progress is not None and (type(progress) not in (int, float) or not 0 <= progress <= 100):
        raise CannotConnect
    stamp = values["last_success"]
    if stamp is not None:
        try:
            stamp = datetime.fromisoformat(stamp)
        except (ValueError, TypeError):
            raise CannotConnect from None
        if stamp.tzinfo is None:
            raise CannotConnect
    return {
        "instance": payload["instance"],
        "version": version,
        "state": {key: values[key] for key in (*SWITCHES, "status", "action", "source_count", "target_count")}
        | {"progress": progress, "last_success": stamp},
    }


async def async_fetch(
    hass: HomeAssistant, host: str, token: str, instance: str | None = None
) -> dict[str, Any]:
    """Check all settings again before sending credentials, including stored entries."""
    if not valid_host(host):
        raise CannotConnect
    if not valid_hex(token, 64):
        raise InvalidAuth
    session = async_get_clientsession(hass)
    try:
        async with session.get(
            f"http://{host}:{PORT}/api/telemetry",
            headers={"Authorization": f"Bearer {token}"},
            allow_redirects=False,
            timeout=ClientTimeout(total=6),
        ) as response:
            if response.status in (401, 403):
                raise InvalidAuth
            if response.status != 200:
                raise CannotConnect
            return parse_response(await response.json(), instance)
    except (ClientError, TimeoutError, ValueError):
        raise CannotConnect from None
