"""Switch platform for ESP-NOW Mesh (Relay Control)."""
import logging
from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
import homeassistant.helpers.device_registry as dr
from homeassistant.core import callback
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up the switch platform."""
    _LOGGER.warning("[SWITCH PLATFORM] Initialized and waiting for discovery signals.")
    gateway = hass.data[DOMAIN][config_entry.entry_id]

    async def async_discover_node(data):
        mac = data["mac"]
        _LOGGER.warning(f"[SWITCH PLATFORM] Processing discovery for MAC: {mac}")
        async_add_entities([ESPNowRelay(gateway, mac)])
        _LOGGER.warning(f"[SWITCH PLATFORM] Successfully added Relay entity for MAC: {mac}")

    config_entry.async_on_unload(
        async_dispatcher_connect(hass, "espnow_mesh_discovery", async_discover_node)
    )

class ESPNowRelay(SwitchEntity):
    """Representation of an ESP-NOW Relay."""

    def __init__(self, gateway, mac):
        self._gateway = gateway
        self._mac = mac
        self._is_on = False
        
        self._attr_has_entity_name = True
        self._attr_name = "Relay"
        self._attr_unique_id = f"{mac}_relay"
        self._attr_should_poll = False
        
        # Proper Device Registry implementation
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._mac)},
            connections={(dr.CONNECTION_NETWORK_MAC, self._mac)},
            name=f"ESP-NOW Node {self._mac}",
            manufacturer="Custom ESP-NOW",
            model="ESP-01 Mesh Node"
        )

    async def async_added_to_hass(self):
        """Register callbacks when added to Home Assistant."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, f"espnow_mesh_upd_{self._mac}", self._handle_update
            )
        )

    @callback
    def _handle_update(self, data):
        """Update state from gateway data. Forced to run on main event loop."""
        new_state = (data.get("relay") == 1)
        if self._is_on != new_state:
            self._is_on = new_state
            self.async_write_ha_state()

    @property
    def is_on(self):
        """Return true if switch is on."""
        return self._is_on

    async def async_turn_on(self, **kwargs):
        """Turn the switch on."""
        await self._gateway.send_command(self._mac, True)
        self._is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        """Turn the switch off."""
        await self._gateway.send_command(self._mac, False)
        self._is_on = False
        self.async_write_ha_state()