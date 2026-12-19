"""Pair a local Restic Backup app through Supervisor or a manual setup form."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .api import CannotConnect, InvalidAuth, WrongInstance, async_fetch, valid_hex, valid_host
from .const import CONF_INSTANCE, DOMAIN, NAME, PORT

TOKEN_INPUT = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class ResticBackupConfigFlow(ConfigFlow, domain=DOMAIN):
    """Keep the secret out of the discovery title, forms and error messages."""

    VERSION = 1
    _discovered: dict[str, str]

    async def async_step_hassio(self, discovery_info: HassioServiceInfo) -> ConfigFlowResult:
        """Check that the advertised service belongs to the announcing app."""
        data = discovery_info.config
        if not isinstance(data, dict):
            return self.async_abort(reason="invalid_discovery")
        host = data.get(CONF_HOST)
        token = data.get(CONF_TOKEN)
        instance = data.get(CONF_INSTANCE)
        if (
            not valid_host(host)
            or discovery_info.slug != host.replace("-", "_")
            or data.get(CONF_PORT) != PORT
            or not valid_hex(instance, 32)
            or not valid_hex(token, 64)
        ):
            return self.async_abort(reason="invalid_discovery")
        await self.async_set_unique_id(instance)
        self._abort_if_unique_id_configured()
        self._discovered = {CONF_HOST: host, CONF_TOKEN: token, CONF_INSTANCE: instance}
        self.context["title_placeholders"] = {"host": host}
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Verify the instance before saving the discovered credentials."""
        data = self._discovered
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await async_fetch(self.hass, data[CONF_HOST], data[CONF_TOKEN], data[CONF_INSTANCE])
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                return self.async_abort(reason="invalid_discovery")
            except WrongInstance:
                return self.async_abort(reason="wrong_instance")
            else:
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=NAME, data=data)
        return self.async_show_form(
            step_id="hassio_confirm",
            data_schema=vol.Schema({}),
            description_placeholders={"host": data[CONF_HOST]},
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pair by Supervisor DNS name and the app's read-only token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST]
            token = user_input[CONF_TOKEN]
            if not valid_host(host):
                errors[CONF_HOST] = "invalid_host"
            elif not valid_hex(token, 64):
                errors[CONF_TOKEN] = "invalid_auth"
            else:
                try:
                    result = await async_fetch(self.hass, host, token)
                except CannotConnect:
                    errors["base"] = "cannot_connect"
                except InvalidAuth:
                    errors[CONF_TOKEN] = "invalid_auth"
                else:
                    instance = result[CONF_INSTANCE]
                    await self.async_set_unique_id(instance)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=NAME,
                        data={CONF_HOST: host, CONF_TOKEN: token, CONF_INSTANCE: instance},
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str, vol.Required(CONF_TOKEN): TOKEN_INPUT}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Request a replacement key for the same installation."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Update only the rejected credential, preserving registry identities."""
        entry = self._get_reauth_entry()
        host = entry.data[CONF_HOST]
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN]
            try:
                await async_fetch(self.hass, host, token, entry.data[CONF_INSTANCE])
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors[CONF_TOKEN] = "invalid_auth"
            except WrongInstance:
                return self.async_abort(reason="wrong_instance")
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKEN: token}, reason="reauth_successful"
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders={"host": host},
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): TOKEN_INPUT}),
            errors=errors,
        )
