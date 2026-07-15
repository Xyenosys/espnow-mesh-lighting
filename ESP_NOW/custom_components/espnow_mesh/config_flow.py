"""Config flow for ESP-NOW Mesh integration."""

from __future__ import annotations

import ipaddress
import re

import voluptuous as vol
from homeassistant import config_entries

from .const import CONF_HOST, DOMAIN

_HOST_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)"
    r"(?:\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*\.?$"
)


class ESPNowConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ESP-NOW Mesh."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if not _valid_host(host):
                errors[CONF_HOST] = "invalid_host"
            else:
                await self.async_set_unique_id(host.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"ESP-NOW Gateway ({host})",
                    data={CONF_HOST: host},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )


def _valid_host(host: str) -> bool:
    """Return true if host is a valid IP address or local DNS name."""
    if not host or any(char.isspace() for char in host):
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        # Allow simple local DNS names, e.g. espnow-gateway.local.
        return bool(_HOST_RE.fullmatch(host))
