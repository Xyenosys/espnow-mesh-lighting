"""Bridge logic between the ESP32 TCP server and Home Assistant."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import (
    CONNECT_TIMEOUT,
    DEFAULT_GATEWAY_PORT,
    RECONNECT_DELAY,
    SIGNAL_DISCOVERY,
    SIGNAL_UPDATE,
)

_LOGGER = logging.getLogger(__name__)


class ESPNowGateway:
    """Manage the persistent TCP connection to the ESP32 gateway."""

    def __init__(self, hass: HomeAssistant, host: str, entry) -> None:
        """Initialize the gateway connection manager."""
        self.hass = hass
        self.host = host
        self.entry = entry
        self.writer: asyncio.StreamWriter | None = None
        self.known_macs: set[str] = set()
        self._running = True
        self._connection_task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start the background connection task."""
        if self._connection_task is None or self._connection_task.done():
            self._connection_task = asyncio.create_task(self.connect())

    async def connect(self) -> None:
        """Maintain a persistent connection to the ESP32 gateway."""
        while self._running:
            try:
                _LOGGER.info(
                    "Connecting to ESP-NOW gateway at %s:%s",
                    self.host,
                    DEFAULT_GATEWAY_PORT,
                )
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, DEFAULT_GATEWAY_PORT),
                    timeout=CONNECT_TIMEOUT,
                )
                self.writer = writer
                _LOGGER.info("Connected to ESP-NOW gateway at %s", self.host)

                await self._read_loop(reader)

            except asyncio.CancelledError:
                raise
            except asyncio.TimeoutError:
                _LOGGER.warning(
                    "Connection to ESP-NOW gateway %s timed out; retrying in %ss",
                    self.host,
                    RECONNECT_DELAY,
                )
            except OSError as err:
                _LOGGER.warning(
                    "ESP-NOW gateway connection error for %s: %s; retrying in %ss",
                    self.host,
                    err,
                    RECONNECT_DELAY,
                )
            except Exception:
                _LOGGER.exception("Unexpected ESP-NOW gateway connection error")
            finally:
                await self._close_writer()

            if self._running:
                await asyncio.sleep(RECONNECT_DELAY)

    async def _read_loop(self, reader: asyncio.StreamReader) -> None:
        """Read gateway messages until disconnected."""
        while self._running:
            line = await reader.readline()
            if not line:
                _LOGGER.warning("ESP-NOW gateway closed the TCP connection")
                return

            msg = line.decode("utf-8", errors="replace").strip()
            if not msg:
                continue

            _LOGGER.debug("Received ESP-NOW gateway payload: %s", msg)
            await self._handle_payload(msg)

    async def _handle_payload(self, msg: str) -> None:
        """Decode and dispatch one JSON payload from the gateway."""
        try:
            data = json.loads(msg)
        except json.JSONDecodeError:
            _LOGGER.warning("Ignoring invalid JSON from ESP-NOW gateway: %s", msg)
            return

        if not isinstance(data, dict):
            _LOGGER.warning("Ignoring non-object JSON from ESP-NOW gateway: %s", msg)
            return

        mac = data.get("mac")
        if not isinstance(mac, str) or not mac:
            _LOGGER.warning("Ignoring ESP-NOW payload without a valid MAC: %s", data)
            return

        if mac not in self.known_macs:
            self.known_macs.add(mac)
            _LOGGER.info("Discovered ESP-NOW node %s", mac)
            async_dispatcher_send(self.hass, SIGNAL_DISCOVERY, data)
            # Give dynamically-created entities enough time to register update listeners
            # before the first state update is dispatched.
            await asyncio.sleep(0.2)

        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(mac=mac), data)

    async def send_command(self, mac: str, relay_state: bool) -> bool:
        """Send a relay command to one node through the gateway."""
        if self.writer is None or self.writer.is_closing():
            _LOGGER.warning(
                "Cannot send command to %s because the ESP-NOW gateway is disconnected",
                mac,
            )
            return False

        payload: dict[str, Any] = {"mac": mac, "relay": 1 if relay_state else 0}
        line = json.dumps(payload, separators=(",", ":")) + "\n"

        try:
            _LOGGER.debug("Sending ESP-NOW command: %s", line.strip())
            self.writer.write(line.encode("utf-8"))
            await self.writer.drain()
            return True
        except OSError as err:
            _LOGGER.warning("Failed to send command to %s: %s", mac, err)
            await self._close_writer()
            return False

    async def _close_writer(self) -> None:
        """Close and clear the active TCP writer."""
        writer = self.writer
        self.writer = None
        if writer is not None and not writer.is_closing():
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def stop(self) -> None:
        """Shut down the gateway connection task."""
        _LOGGER.info("Stopping ESP-NOW gateway connection task")
        self._running = False

        if self._connection_task:
            self._connection_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._connection_task

        await self._close_writer()
