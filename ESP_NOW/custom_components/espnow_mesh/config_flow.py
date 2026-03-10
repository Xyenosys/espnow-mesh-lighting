"""Config flow for ESP-NOW Mesh integration."""
import voluptuous as vol
from homeassistant import config_entries
from .const import DOMAIN, CONF_HOST

class ESPNowConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ESP-NOW Mesh."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        if user_input is not None:
            return self.async_create_entry(title="ESP-NOW Gateway", data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_HOST): str,
            })
        )