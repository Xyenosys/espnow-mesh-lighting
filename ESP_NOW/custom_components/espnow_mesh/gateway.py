"""Bridge logic between TCP and Home Assistant Dispatcher."""
import asyncio
import json
import logging
from homeassistant.helpers.dispatcher import async_dispatcher_send

_LOGGER = logging.getLogger(__name__)

class ESPNowGateway:
    """Manages the TCP connection to the ESP32 Gateway."""

    def __init__(self, hass, host, entry):
        """Initialize the gateway connection manager."""
        self.hass = hass
        self.host = host
        self.entry = entry
        self.writer = None
        self.known_macs = set()
        self._running = True
        self._connection_task = None

    async def start(self):
        """Start the background connection task."""
        self._connection_task = asyncio.create_task(self.connect())

    async def connect(self):
        """Maintain persistent connection to the ESP32 Gateway."""
        while self._running:
            try:
                _LOGGER.warning(f"[TCP CLIENT] Attempting connection to Gateway at {self.host}:8266...")
                
                reader, self.writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, 8266), 
                    timeout=10.0
                )
                
                _LOGGER.warning("[TCP CLIENT] Connection Established Successfully!")
                
                while self._running:
                    line = await reader.readline()
                    
                    if not line:
                        _LOGGER.warning("[TCP CLIENT] Gateway closed the connection. Reconnecting...")
                        break
                    
                    msg = line.decode().strip()
                    if not msg:
                        continue
                        
                    _LOGGER.warning(f"[TCP RECV] RAW DATA: {msg}")
                    
                    try:
                        data = json.loads(msg)
                        mac = data.get("mac")
                        if not mac:
                            _LOGGER.warning("[TCP PARSE] Missing 'mac' in JSON payload.")
                            continue

                        # Trigger discovery if this is the first time HA sees the MAC this session
                        if mac not in self.known_macs:
                            _LOGGER.warning(f"[DISCOVERY] First time seeing MAC {mac}. Triggering entity creation.")
                            self.known_macs.add(mac)
                            async_dispatcher_send(self.hass, "espnow_mesh_discovery", data)
                            # Wait slightly to allow HA to build the entities
                            await asyncio.sleep(0.5)

                        # Dispatch state update to the entities
                        _LOGGER.warning(f"[DISPATCH] Sending update signal to entities for MAC {mac}")
                        async_dispatcher_send(self.hass, f"espnow_mesh_upd_{mac}", data)

                    except json.JSONDecodeError as e:
                        _LOGGER.warning(f"[TCP PARSE ERROR] Invalid JSON: {e} | Payload: {msg}")
                    except Exception as e:
                        _LOGGER.warning(f"[TCP ROUTING ERROR] Unexpected error processing packet: {e}")

            except asyncio.TimeoutError:
                if self._running:
                    _LOGGER.warning("[TCP CLIENT] Connection timed out. Retrying in 5s...")
                    self.writer = None
                    await asyncio.sleep(5)
            except Exception as e:
                if self._running:
                    _LOGGER.warning(f"[TCP CLIENT] Connection error: {e}. Retrying in 5s...")
                    self.writer = None
                    await asyncio.sleep(5)

    async def send_command(self, mac, relay_state):
        """Send command to Gateway for a specific Node."""
        if self.writer:
            try:
                val = 1 if relay_state else 0
                payload = json.dumps({
                    "mac": mac,
                    "relay": val
                }) + "\n"
                
                _LOGGER.warning(f"[TCP SEND] Transmitting command: {payload.strip()}")
                self.writer.write(payload.encode())
                await self.writer.drain()
            except Exception as e:
                _LOGGER.warning(f"[TCP SEND ERROR] Failed to send command to {mac}: {e}")
                self.writer = None
        else:
            _LOGGER.warning(f"[TCP SEND ERROR] Cannot send command to {mac}, Gateway is disconnected.")

    async def stop(self):
        """Shut down the gateway connection."""
        _LOGGER.warning("[TCP CLIENT] Shutting down connection task.")
        self._running = False
        
        if self._connection_task:
            self._connection_task.cancel()
            
        if self.writer:
            self.writer.close()
            try:
                await self.writer.wait_closed()
            except Exception as e:
                _LOGGER.warning(f"[TCP CLIENT] Error while closing socket: {e}")