"""The ESP-NOW Mesh integration."""
import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from .const import DOMAIN
from .gateway import ESPNowGateway

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["switch", "sensor", "binary_sensor"]

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up ESP-NOW Mesh from a config entry."""
    _LOGGER.warning("=== INITIALIZING ESP-NOW MESH INTEGRATION ===")
    
    hass.data.setdefault(DOMAIN, {})
    
    host = entry.data.get("host")
    gateway = ESPNowGateway(hass, host, entry)
    hass.data[DOMAIN][entry.entry_id] = gateway

    # We MUST await this completely before starting the gateway TCP connection.
    # This ensures that switch, sensor, and binary_sensor are fully loaded
    # and their async_dispatcher_connect listeners are actively waiting.
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _LOGGER.warning("=== PLATFORMS LOADED, STARTING GATEWAY CONNECTION ===")

    # Start the TCP background connection task.
    await gateway.start()
    
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.warning("=== UNLOADING ESP-NOW MESH INTEGRATION ===")
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        gateway = hass.data[DOMAIN].pop(entry.entry_id)
        await gateway.stop()
    return unload_ok