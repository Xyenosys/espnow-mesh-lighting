"""Constants for the ESP-NOW Mesh integration."""

DOMAIN = "espnow_mesh"
CONF_HOST = "host"

DEFAULT_GATEWAY_PORT = 8266
CONNECT_TIMEOUT = 10.0
RECONNECT_DELAY = 5

SIGNAL_DISCOVERY = f"{DOMAIN}_discovery"
SIGNAL_UPDATE = f"{DOMAIN}_upd_{{mac}}"
