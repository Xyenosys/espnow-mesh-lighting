"""Sensor platform for ESP-NOW Mesh signal strength."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
import homeassistant.helpers.device_registry as dr

from .const import DOMAIN, SIGNAL_DISCOVERY, SIGNAL_UPDATE

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities) -> None:
    """Set up the sensor platform."""

    async def async_discover_node(data):
        mac = data["mac"]
        _LOGGER.info("Adding ESP-NOW RSSI sensor for node %s", mac)
        async_add_entities([ESPNowRSSISensor(mac)])

    config_entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_DISCOVERY, async_discover_node)
    )


class ESPNowRSSISensor(SensorEntity):
    """Signal strength sensor for an ESP-NOW node."""

    def __init__(self, mac: str) -> None:
        self._mac = mac
        self._state = None

        self._attr_has_entity_name = True
        self._attr_name = "Signal Strength"
        self._attr_unique_id = f"{mac}_rssi"
        self._attr_native_unit_of_measurement = "dBm"
        self._attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
        self._attr_should_poll = False
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._mac)},
            connections={(dr.CONNECTION_NETWORK_MAC, self._mac)},
            name=f"ESP-NOW Node {self._mac}",
            manufacturer="Custom ESP-NOW",
            model="ESP-01 Mesh Node",
        )

    async def async_added_to_hass(self) -> None:
        """Register callbacks when added to Home Assistant."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_UPDATE.format(mac=self._mac),
                self._handle_update,
            )
        )

    @callback
    def _handle_update(self, data) -> None:
        """Update state from gateway data."""
        new_rssi = data.get("rssi")
        if self._state != new_rssi:
            self._state = new_rssi
            self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the native value of the sensor."""
        return self._state
