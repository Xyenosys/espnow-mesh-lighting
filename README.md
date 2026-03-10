# ESP-NOW Mesh Lighting for Home Assistant

A highly scalable, low-latency, and offline-first smart lighting system. This project uses the native **ESP-NOW** radio protocol to bypass standard WiFi congestion, allowing a single ESP32 Gateway to reliably control up to 500+ ESP-01 lighting nodes. 

It includes a custom **Home Assistant Integration** (Local Push via TCP) for instantaneous state updates and control, completely independent of MQTT or ESPHome.

## ✨ Key Features
* **Massive Scalability:** Custom "Just-in-Time" dynamic peer management bypasses the ESP32's 20-peer hardware limit, supporting hundreds of nodes.
* **Zero-Config Nodes:** ESP-01 nodes automatically scan, discover, and lock onto the Gateway's radio channel on boot. No hardcoding MAC addresses.
* **Ultra-Low Latency:** Uses lightweight 16-byte binary packets over ESP-NOW for near-instantaneous communication.
* **Emergency Fallback (Mains Failure):** If the Gateway detects a router/mains failure, it broadcasts an emergency alert. Nodes automatically sever their mains relay and fallback to a 12V/24V backup LED circuit (MOSFET) controlled by the same physical wall switch.
* **Absolute Physical State:** Physical wall switches act as the absolute state master, seamlessly syncing with Home Assistant without "ghost toggling."
* **Auto-Discovery:** Nodes automatically appear in Home Assistant's Device Registry the moment they are powered on.

---

## 🏗️ System Architecture

1. **The Nodes (ESP-01):** Embedded in the wall/ceiling. Monitors a physical latching switch, controls a Mains Relay, and controls a Backup LED MOSFET. Communicates *only* via ESP-NOW.
2. **The Gateway (ESP32):** Sits on the local network. Acts as a bridge. Translates 16-byte ESP-NOW binary packets into JSON and pushes them over a persistent TCP socket.
3. **Home Assistant (Python Integration):** Connects to the Gateway's TCP socket. Dynamically generates Devices, Relays, Wall Switch sensors, Mains Status sensors, and RSSI diagnostics.

---

## 🛠️ Hardware Requirements

### Gateway
* 1x **ESP32** (A board with an External Antenna, like the ESP32-WROOM-32U, is highly recommended for whole-house coverage).

### Nodes (Per Light)
* 1x **ESP-01** (ESP8266)
* 1x **Mains Relay Module** (Active Low, connected to GPIO 0)
* 1x **MOSFET Module** (For 20W Backup LED, Active High, connected to GPIO 2)
* 1x **Standard Latching Wall Switch** (Wired between GND and GPIO 3 / RX)

*Note: Because GPIO 3 (RX) is used for the wall switch, the ESP-01 must be programmed via a USB adapter before installation.*

---

## 🚀 Installation & Setup

### 1. Flash the ESP32 Gateway
1. Open `Hardware/ESP32_Gateway/ESP32_Gateway.ino` in the Arduino IDE.
2. Install the **ArduinoJson** library via the Library Manager.
3. Update the WiFi credentials:

   const char* WIFI_SSID = "YOUR_WIFI_SSID";
   const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

    Compile and upload to your ESP32.

    Open the Serial Monitor (115200 baud) to verify it connects to your WiFi and starts the TCP server on port 8266. Note the Gateway's IP address.

2. Flash the ESP-01 Nodes

    Open Hardware/ESP01_Node/ESP01_Node.ino in the Arduino IDE.

    Connect your ESP-01 to a USB programmer.

    Compile and upload.

    No configuration is needed! The node will automatically find the Gateway (MESH_SYNC_GATEWAY) and sync to its channel.

3. Install the Home Assistant Integration

    Copy the custom_components/espnow_mesh folder into your Home Assistant config/custom_components/ directory.

    Restart Home Assistant.

    Go to Settings > Devices & Services > Add Integration.

    Search for ESP-NOW Mesh Lighting.

    Enter the IP Address of your ESP32 Gateway.

    Click Submit.

💡 Usage

Once the integration is configured:

    Power on an ESP-01 Node.

    The Node will scan for the Gateway, lock onto its channel, and send a Discovery packet.

    Home Assistant will instantly create a new Device named ESP-NOW Node <MAC_ADDRESS>.

    Inside this device, you will find:

        Relay (Switch entity to control the light)

        Wall Switch (Binary Sensor showing the physical switch position)

        Mains Status (Binary Sensor showing if the network/mains are healthy)

        Signal Strength (Sensor showing the ESP-NOW RSSI in dBm)

🐛 Troubleshooting

    Nodes aren't showing up in Home Assistant:

        Check the ESP32 Gateway Serial Monitor. If you see [RADIO RX] From: <MAC>, the radio link is working, but Home Assistant isn't connected to the TCP socket. Check your HA logs.

        If the ESP32 Serial Monitor is silent, the ESP-01 is out of range or cannot find the MESH_SYNC_GATEWAY SSID to sync its channel.

    Physical switch does nothing: Ensure your wall switch is pulling GPIO 3 (RX) to Ground.

    Entities say "Unknown": Ensure you have restarted Home Assistant after copying the files. Check the HA logs for any Python errors.

📄 License

This project is open-source and available under the MIT License.
### Next Steps for GitHub
1. Initialize a git repository in your project folder (`git init`).
2. Add your files (`git add .`).
3. Commit (`git commit -m "Initial commit of ESP-NOW Mesh Lighting"`).
4. Push to your GitHub repository.

You now have a fully documented, production-ready system to share with the world! Let me know if you need to adjust any hardware pinouts or descriptions in the README before you publish.