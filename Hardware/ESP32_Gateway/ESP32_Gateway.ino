#include <WiFi.h>
#include <esp_now.h>
#include <ArduinoJson.h>

// --- Configuration ---
const char* WIFI_SSID = "Wifi_SSID"; //Change This
const char* WIFI_PASS = "WIFI_PASS"; //Change This 
const char* SYNC_SSID = "MESH_SYNC_GATEWAY"; // Nodes scan for this
const uint16_t TCP_PORT = 8266;
const uint8_t HEADER_BYTE = 0xAA;

// --- System State ---
WiFiServer tcpServer(TCP_PORT);
WiFiClient haClient;
uint8_t current_seq = 0;
bool last_wifi_stat = false;
unsigned long last_health_check = 0;
unsigned long last_mains_broadcast = 0;
const unsigned long MAINS_BROADCAST_INTERVAL_MS = 30000;

// --- Binary Packet Structure (Must match Node exactly) ---
struct __attribute__((packed)) EspNowPacket {
    uint8_t header;    // 0xAA
    uint8_t type;      // 0x01: Heartbeat/Discovery, 0x02: Command, 0x03: ACK, 0x04: MainsAlert
    uint8_t seq;
    uint8_t relay;
    uint8_t wall_sw;
    uint8_t mains;
    int8_t  rssi;
    uint8_t padding[9];
};

// --- Utilities ---
String macToStr(const uint8_t* mac) {
    char buf[20];
    snprintf(buf, sizeof(buf), "%02X:%02X:%02X:%02X:%02X:%02X", 
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    return String(buf);
}

bool strToMac(const char* macStr, uint8_t* macBytes) {
    if (macStr == nullptr) return false;

    return sscanf(macStr, "%hhx:%hhx:%hhx:%hhx:%hhx:%hhx",
                  &macBytes[0], &macBytes[1], &macBytes[2],
                  &macBytes[3], &macBytes[4], &macBytes[5]) == 6;
}

/**
 * ESP-NOW SEND CALLBACK
 * Triggered when the Gateway finishes a transmission.
 */
void on_data_sent(const uint8_t *mac_addr, esp_now_send_status_t status) {
    if (status != ESP_NOW_SEND_SUCCESS) {
        Serial.printf("[RADIO TX] Failed to reach Node %s\n", macToStr(mac_addr).c_str());
    }
}

/**
 * ESP-NOW RECV CALLBACK
 * Triggered whenever ANY node sends data to the Gateway.
 */
void on_data_recv(const uint8_t *mac_addr, const uint8_t *incomingData, int len) {
    if (len < sizeof(EspNowPacket)) {
        Serial.println("[RADIO RX] Received undersized packet. Dropping.");
        return;
    }
    
    EspNowPacket pkt;
    memcpy(&pkt, incomingData, sizeof(EspNowPacket));
    
    if (pkt.header != HEADER_BYTE) {
        Serial.printf("[RADIO RX] Invalid Header (0x%02X). Expected 0xAA. Dropping.\n", pkt.header);
        return;
    }

    String sender = macToStr(mac_addr);
    Serial.printf("[RADIO RX] From: %s | Type: 0x%02X | Relay: %d | Sw: %d | RSSI: %d\n", 
                  sender.c_str(), pkt.type, pkt.relay, pkt.wall_sw, pkt.rssi);

    // Forward to Home Assistant via TCP
    if (haClient && haClient.connected()) {
        StaticJsonDocument<512> doc;
        doc["mac"] = sender;
        doc["relay"] = pkt.relay;
        doc["switch"] = pkt.wall_sw;
        doc["mains"] = pkt.mains;
        doc["rssi"] = pkt.rssi;
        
        // Tag packet type for HA logic
        if (pkt.type == 0x01) doc["type"] = "discovery";
        else if (pkt.type == 0x03) doc["type"] = "ack";
        else doc["type"] = "update";

        String out;
        serializeJson(doc, out);
        haClient.println(out); 
        Serial.printf("[TCP TX] Forwarded to HA: %s\n", out.c_str());
    } else {
        Serial.println("[TCP RX] Packet dropped - Home Assistant is not currently connected to Gateway.");
    }
}

/**
 * MAINS STATUS BROADCAST
 * Notifies all nodes if the gateway's WiFi (and thus likely Mains) is lost.
 */
void broadcast_mains(bool healthy) {
    EspNowPacket pkt;
    memset(&pkt, 0, sizeof(pkt));
    pkt.header = HEADER_BYTE;
    pkt.type = 0x04; // Mains Alert
    pkt.mains = healthy ? 1 : 0;
    
    uint8_t bcast[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    esp_now_send(bcast, (uint8_t *)&pkt, sizeof(pkt));
    Serial.printf("[RADIO TX] Broadcasted Mains Healthy = %s\n", healthy ? "TRUE" : "FALSE");
}

/**
 * JIT PEER MANAGEMENT
 * Ensures we can send commands to 100s of nodes without hitting the 20-peer hardware limit.
 */
void prepare_peer(const uint8_t* mac) {
    if (esp_now_is_peer_exist(mac)) return;

    esp_now_peer_num_t peer_num;
    if (esp_now_get_peer_num(&peer_num) == ESP_OK) {
        // Corrected member name: total_num (replaces total_count)
        if (peer_num.total_num >= 19) {
            Serial.println("[SYSTEM] Peer table full (>19). Purging dynamic cache...");
            
            esp_now_peer_info_t peer;
            // Iterate and remove non-broadcast peers
            bool from_head = true;
            while (esp_now_fetch_peer(from_head, &peer) == ESP_OK) {
                from_head = false;
                bool is_bcast = true;
                for(int i=0; i<6; i++) if(peer.peer_addr[i] != 0xFF) is_bcast = false;
                
                if(!is_bcast) {
                    esp_now_del_peer(peer.peer_addr);
                    break; // Just remove one to make room
                }
            }
        }
    }

    esp_now_peer_info_t peerInfo = {};
    memcpy(peerInfo.peer_addr, mac, 6);
    peerInfo.channel = WiFi.channel();
    peerInfo.encrypt = false;
    
    if (esp_now_add_peer(&peerInfo) != ESP_OK) {
        Serial.println("[SYSTEM] Failed to add peer to hardware table.");
    } else {
        Serial.printf("[SYSTEM] Added Peer %s to hardware table.\n", macToStr(mac).c_str());
    }
}

void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.println("\n\n================================================");
    Serial.println("   ESP-NOW PRODUCTION GATEWAY V3.0 - VERBOSE");
    Serial.println("================================================\n");

    // 1. Connect to Home WiFi
    Serial.printf("[WIFI] Connecting to SSID: %s\n", WIFI_SSID);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
    while (WiFi.status() != WL_CONNECTED) { 
        delay(500); 
        Serial.print("."); 
    }
    Serial.println("\n[WIFI] Connected Successfully.");

    // 2. Setup Discovery SoftAP on the SAME channel
    // It is critical that AP and STA share the same channel for ESP-NOW.
    WiFi.softAP(SYNC_SSID, NULL, WiFi.channel());
    Serial.printf("[WIFI] AP '%s' active on Channel %d\n", SYNC_SSID, WiFi.channel());

    // 3. Init ESP-NOW
    WiFi.mode(WIFI_AP_STA);
    if (esp_now_init() != ESP_OK) {
        Serial.println("[FATAL] ESP-NOW Core failed to initialize.");
        return;
    }
    esp_now_register_recv_cb(on_data_recv);
    esp_now_register_send_cb(on_data_sent);

    // Register broadcast peer so we can send global alerts
    uint8_t bcast[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    esp_now_peer_info_t peerInfo = {};
    memcpy(peerInfo.peer_addr, bcast, 6);
    peerInfo.channel = WiFi.channel();
    peerInfo.encrypt = false;
    esp_now_add_peer(&peerInfo);

    // 4. Start TCP Server
    tcpServer.begin();
    Serial.printf("[TCP] Server active on port %d. Gateway IP: %s\n", TCP_PORT, WiFi.localIP().toString().c_str());
}

void loop() {
    // 1. Handle Home Assistant Connection
    if (!haClient || !haClient.connected()) {
        haClient = tcpServer.available();
        if (haClient) {
            haClient.setNoDelay(true); // Disable Nagle's algorithm for low latency
            haClient.setTimeout(50);   // Avoid long blocking reads in the main loop
            Serial.println("\n[SYSTEM] >>> HOME ASSISTANT CONNECTION ESTABLISHED");
        }
    }

    // 2. Process Incoming Commands from Home Assistant (JSON)
    if (haClient && haClient.available()) {
        String line = haClient.readStringUntil('\n');
        Serial.printf("[TCP RX] Command from HA: %s\n", line.c_str());
        
        StaticJsonDocument<512> doc;
        DeserializationError err = deserializeJson(doc, line);

        if (!err && doc.containsKey("mac") && doc.containsKey("relay")) {
            uint8_t target_mac[6];
            bool valid_command = true;

            if (!strToMac(doc["mac"], target_mac)) {
                Serial.println("[TCP RX] JSON Error: Invalid MAC address.");
                valid_command = false;
            }

            if (!doc["relay"].is<int>()) {
                Serial.println("[TCP RX] JSON Error: Relay must be 0 or 1.");
                valid_command = false;
            }

            if (valid_command) {
                // Ensure node is in peer table before sending
                prepare_peer(target_mac);

                EspNowPacket pkt;
                memset(&pkt, 0, sizeof(pkt));
                pkt.header = HEADER_BYTE;
                pkt.type = 0x02; // Command type
                pkt.seq = current_seq++;
                pkt.relay = doc["relay"].as<int>() ? 1 : 0;
                pkt.mains = 1; // Reporting healthy as we are receiving HA commands

                // Send command with 3 immediate retries if radio busy
                bool success = false;
                for(int r=0; r<3; r++) {
                    if(esp_now_send(target_mac, (uint8_t *)&pkt, sizeof(pkt)) == ESP_OK) {
                        success = true;
                        break;
                    }
                    delay(10);
                }

                if (success) {
                    Serial.printf("[RADIO TX] Sent RELAY=%d to Node %s\n", pkt.relay, doc["mac"].as<const char*>());
                } else {
                    Serial.println("[RADIO TX] CRITICAL: Radio busy/failed to queue packet.");
                }
            }
        } else {
            Serial.println("[TCP RX] JSON Error: Invalid format or missing MAC.");
        }
    }

    // 3. Monitor WiFi (Mains Failure Simulation)
    bool current_wifi = (WiFi.status() == WL_CONNECTED);
    if (current_wifi != last_wifi_stat) {
        Serial.printf("[WIFI] Status changed. Healthy: %s\n", current_wifi ? "YES" : "NO");
        broadcast_mains(current_wifi);
        last_wifi_stat = current_wifi;
        last_mains_broadcast = millis();
    }

    // Periodically rebroadcast mains state so rebooted nodes resync after outages.
    if (millis() - last_mains_broadcast > MAINS_BROADCAST_INTERVAL_MS) {
        broadcast_mains(current_wifi);
        last_mains_broadcast = millis();
    }

    // 4. Diagnostic Heartbeat (Every 60s)
    if (millis() - last_health_check > 60000) {
        esp_now_peer_num_t p_num;
        esp_now_get_peer_num(&p_num);
        Serial.printf("[HEALTH] Uptime: %lu s | Peers in table: %d | HA Connected: %s\n", 
                      millis()/1000, p_num.total_num, (haClient && haClient.connected() ? "YES" : "NO"));
        last_health_check = millis();
    }

    delay(1); // Yield for system background tasks
}