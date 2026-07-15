"""Binary sensor platform for ESP-NOW Mesh."""

from __future__ import annotations

import logging

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
import homeassistant.helpers.device_registry as dr

from .const import DOMAIN, SIGNAL_DISCOVERY, SIGNAL_UPDATE

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities) -> None:
    """Set up the binary sensor platform."""

    async def async_discover_node(data):
        mac = data["mac"]
        _LOGGER.info("Adding ESP-NOW binary sensors for node %s", mac)
        async_add_entities([ESPNowWallSwitch(mac), ESPNowMainsStatus(mac)])

    config_entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_DISCOVERY, async_discover_node)
    )


class ESPNowWallSwitch(BinarySensorEntity):
    """Representation of the physical latching wall switch."""

    def __init__(self, mac: str) -> None:
        self._mac = mac
        self._is_on = False

        self._attr_has_entity_name = True
        self._attr_name = "Wall Switch"
        self._attr_unique_id = f"{mac}_wall_switch"
        self._attr_device_class = BinarySensorDeviceClass.POWER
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
        new_state = data.get("switch") == 1
        if self._is_on != new_state:
            self._is_on = new_state
            self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        """Return true if the wall switch is on."""
        return self._is_on


class ESPNowMainsStatus(BinarySensorEntity):
    """Report whether the node sees mains power as healthy."""

    def __init__(self, mac: str) -> None:
        self._mac = mac
        self._is_healthy = True

        self._attr_has_entity_name = True
        self._attr_name = "Mains Status"
        self._attr_unique_id = f"{mac}_mains_status"
        self._attr_device_class = BinarySensorDeviceClass.PLUG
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
        new_state = data.get("mains") == 1
        if self._is_healthy != new_state:
            self._is_healthy = new_state
            self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        """Return true when mains power is reported healthy."""
        return self._is_healthy
