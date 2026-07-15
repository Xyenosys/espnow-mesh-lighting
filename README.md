# ESP-NOW Mesh Lighting for Home Assistant

ESP-NOW Mesh Lighting is a local-first smart lighting system for Home Assistant. It uses ESP-NOW for low-latency radio communication between an ESP32 gateway and ESP-01 lighting nodes, then bridges those packets into Home Assistant through a custom local TCP integration.

The system is designed for installations where lighting should continue to operate without MQTT, ESPHome, cloud services, or a reliable Wi-Fi connection to every node.

## Project Status

This repository contains a working reference implementation for:

- An ESP32 ESP-NOW to TCP gateway
- ESP-01 lighting nodes using 28xx-style relay and backup LED control logic
- A Home Assistant custom integration using local push updates

Review and test all mains-voltage wiring with appropriate electrical safety practices before installation.

## Features

- Local ESP-NOW communication between gateway and nodes
- Home Assistant custom integration with local push updates
- Dynamic node discovery in Home Assistant
- Relay control for each lighting node
- Physical latching wall switch state reporting
- Mains-health reporting for emergency or backup-lighting logic
- RSSI reporting for diagnostics
- Compact fixed-size binary packets between ESP-NOW devices
- TCP JSON bridge between the ESP32 gateway and Home Assistant
- Dynamic ESP-NOW peer management on the gateway to reduce peer-table pressure

## Architecture

The system has three main parts.

### ESP-01 Lighting Node

Each node is installed near a light circuit and communicates only by ESP-NOW. The node:

- Monitors a physical latching wall switch
- Controls a mains relay
- Controls a backup LED MOSFET output
- Sends heartbeat and state packets to the gateway
- Receives relay commands and mains-health broadcasts from the gateway
- Discovers the gateway by scanning for the gateway synchronization SSID

### ESP32 Gateway

The gateway sits on the local network and acts as a bridge. It:

- Connects to the normal Wi-Fi network
- Starts a synchronization SoftAP so nodes can discover the active Wi-Fi channel
- Receives ESP-NOW packets from nodes
- Converts node packets into JSON
- Pushes JSON updates to Home Assistant over TCP port `8266`
- Accepts relay commands from Home Assistant and sends them to nodes over ESP-NOW

### Home Assistant Integration

The custom integration connects to the ESP32 gateway and creates entities for discovered nodes:

- Relay switch
- Wall switch binary sensor
- Mains status binary sensor
- Signal strength sensor

## Repository Layout

```text
.
|-- ESP_NOW/
|   `-- custom_components/
|       `-- espnow_mesh/
|           |-- __init__.py
|           |-- binary_sensor.py
|           |-- config_flow.py
|           |-- const.py
|           |-- gateway.py
|           |-- manifest.json
|           |-- sensor.py
|           |-- strings.json
|           `-- switch.py
|-- Hardware/
|   |-- ESP01_Node/
|   |   `-- ESP01_Node.ino
|   `-- ESP32_Gateway/
|       `-- ESP32_Gateway.ino
`-- README.md
```

## Hardware Requirements

### Gateway

- One ESP32 board
- External antenna recommended for larger installations
- USB cable and Arduino IDE or compatible build environment

### Per Lighting Node

- One ESP-01 module
- One active-low mains relay module connected to GPIO 0
- One MOSFET module for backup LED output connected to GPIO 2
- One latching wall switch wired between GND and GPIO 3 / RX
- Suitable isolated power supply and enclosure for the installation environment

GPIO 3 is the ESP-01 RX pin. The node firmware disables normal serial RX use so GPIO 3 can act as a digital input with internal pull-up. Program the ESP-01 before final installation.

## Firmware Configuration

### ESP32 Gateway Wi-Fi Settings

Edit `Hardware/ESP32_Gateway/ESP32_Gateway.ino` and update:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
```

The gateway starts a synchronization SoftAP using this SSID:

```cpp
const char* SYNC_SSID = "MESH_SYNC_GATEWAY";
```

Nodes scan for this SSID to determine the gateway channel and MAC address. If you change it in the gateway firmware, change it in the node firmware as well.

### Default Node Pin Mapping

The ESP-01 node firmware uses:

| Function | GPIO | Notes |
| --- | --- | --- |
| Mains relay | GPIO 0 | Active low |
| Backup LED MOSFET | GPIO 2 | Active high |
| Wall switch | GPIO 3 / RX | Active low with internal pull-up |

## Installation

### 1. Flash the ESP32 Gateway

1. Open `Hardware/ESP32_Gateway/ESP32_Gateway.ino` in the Arduino IDE.
2. Install the `ArduinoJson` library.
3. Set `WIFI_SSID` and `WIFI_PASS`.
4. Select the correct ESP32 board and port.
5. Compile and upload.
6. Open Serial Monitor at `115200` baud.
7. Confirm that the gateway connects to Wi-Fi and starts the TCP server on port `8266`.
8. Note the gateway IP address for Home Assistant setup.

### 2. Flash the ESP-01 Nodes

1. Open `Hardware/ESP01_Node/ESP01_Node.ino` in the Arduino IDE.
2. Connect the ESP-01 through a suitable USB programmer.
3. Select the correct ESP8266 board profile.
4. Compile and upload.
5. Install the node only after verifying the firmware boots and can scan for the gateway.

The node does not require hardcoded Wi-Fi credentials or a hardcoded gateway MAC address.

### 3. Install the Home Assistant Integration

Copy the integration folder into Home Assistant:

```text
ESP_NOW/custom_components/espnow_mesh
```

Destination:

```text
/config/custom_components/espnow_mesh
```

Then restart Home Assistant.

### 4. Add the Integration in Home Assistant

1. Go to Settings > Devices & services.
2. Select Add Integration.
3. Search for `ESP-NOW Mesh Lighting`.
4. Enter the ESP32 gateway IP address or hostname.
5. Submit the configuration.

## Operation

1. Start the ESP32 gateway and confirm it is connected to Wi-Fi.
2. Start one or more ESP-01 nodes.
3. Each node scans for `MESH_SYNC_GATEWAY`, locks to the gateway channel, and sends a discovery packet.
4. Home Assistant creates device entities when it receives the first packet from a node.
5. Relay commands from Home Assistant are sent to the ESP32 gateway, then forwarded to the target node over ESP-NOW.
6. Physical wall switch changes are reported back to Home Assistant.

## Protocol Overview

### ESP-NOW Packet

Gateway and nodes use a fixed binary packet structure:

```cpp
struct __attribute__((packed)) EspNowPacket {
    uint8_t header;
    uint8_t type;
    uint8_t seq;
    uint8_t relay;
    uint8_t wall_sw;
    uint8_t mains;
    int8_t  rssi;
    uint8_t padding[9];
};
```

Packet types:

| Type | Meaning |
| --- | --- |
| `0x01` | Heartbeat, update, or discovery |
| `0x02` | Relay command |
| `0x03` | Acknowledgement |
| `0x04` | Mains-health alert |

### TCP JSON Bridge

The gateway sends newline-delimited JSON to Home Assistant:

```json
{"mac":"AA:BB:CC:DD:EE:FF","relay":1,"switch":1,"mains":1,"rssi":-54,"type":"discovery"}
```

Home Assistant sends relay commands back to the gateway:

```json
{"mac":"AA:BB:CC:DD:EE:FF","relay":1}
```

## Troubleshooting

### Nodes do not appear in Home Assistant

Check the ESP32 gateway serial monitor.

If you see radio receive logs from the node, ESP-NOW is working and the issue is likely the Home Assistant TCP connection or custom integration setup.

If the gateway serial monitor is silent, check:

- ESP-01 power supply stability
- ESP-NOW range
- Gateway synchronization SSID
- Gateway and node firmware using the same `SYNC_SSID`
- ESP32 gateway Wi-Fi channel

### Home Assistant entities show unknown state

Check that:

- The integration folder is copied to `/config/custom_components/espnow_mesh`
- Home Assistant was restarted after copying the integration
- The configured gateway IP address is correct
- TCP port `8266` is reachable from Home Assistant
- Home Assistant logs do not show Python import or config-flow errors

### Relay commands do not reach a node

Check that:

- The node has sent at least one discovery or heartbeat packet
- The node MAC address in Home Assistant matches the serial logs
- The node is within ESP-NOW range
- The ESP32 gateway serial log does not show peer-table or send failures

### Physical wall switch does not change state

Check that:

- The wall switch pulls GPIO 3 / RX to GND when active
- The ESP-01 was programmed before final installation
- Serial RX is not being used by any additional hardware after installation
- The node has a stable power supply

## Safety Notes

This project may be used with mains-voltage lighting circuits. Mains wiring can cause injury, death, or fire if installed incorrectly. Use proper isolation, fusing, enclosures, strain relief, and qualified electrical review where required by local regulations.

Test each node on a bench before connecting it to a live circuit.

## License

This project is released under the MIT License. See `LICENSE` for details.
