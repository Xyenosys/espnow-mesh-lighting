/**
 * PROJECT: ESP-NOW Production Mesh Lighting (Node)
 * HARDWARE: ESP-01 (ESP8266)
 * 
 * DESIGN DECISIONS & ARCHITECTURE:
 * 1. BINARY PROTOCOL: Using a fixed 16-byte binary structure instead of JSON to minimize 
 *    airtime and CPU cycles on the ESP-01.
 * 
 * 2. SYNC MECHANISM: On boot, the node scans for a specific "Gateway SSID". It extracts 
 *    the WiFi channel and the Gateway's MAC address.
 * 
 * 3. PIN MAPPING (GPIO 3 / RX): GPIO 3 is used for the physical switch. 
 *    Since this is the RX pin, we disable Serial RX functionality to use it as a 
 *    standard digital input with internal pullup.
 * 
 * 4. EMERGENCY MODE (MAINS FAIL): If the Gateway broadcasts a "Mains Failed" packet, 
 *    the node enters Standby. Relay is cut, and the 20W LED (GPIO 2) takes over.
 * 
 * 5. ABSOLUTE SWITCH LOGIC: The physical switch acts as an absolute state master. 
 *    If flipped, the relay will immediately align to the switch's physical position.
 */

#include <ESP8266WiFi.h>
#include <espnow.h>

// --- Hardware Pins ---
#define RELAY_PIN  0    // GPIO 0: Connected to Relay (Active Low)
#define LED_PIN    2    // GPIO 2: Connected to MOSFET for 20W LED (Active High)
#define SWITCH_PIN 3    // GPIO 3 (RX): Physical Switch (Input Pullup, Active Low)

// --- Configuration ---
const char* SYNC_SSID = "MESH_SYNC_GATEWAY";
const uint8_t HEADER_BYTE = 0xAA;

// --- System State ---
uint8_t gateway_mac[6];
int gateway_channel = -1;
bool is_synced = false;
bool mains_healthy = true;
uint8_t last_seq_num = 0;
unsigned long last_heartbeat = 0;
unsigned long last_gateway_scan = 0;
bool last_switch_state = HIGH;
bool scan_in_progress = false;
const unsigned long GATEWAY_SCAN_INTERVAL_MS = 30000;

// --- Binary Packet Structure (16 Bytes) ---
struct __attribute__((packed)) EspNowPacket {
    uint8_t header;    // 0xAA
    uint8_t type;      // 0x01: Heartbeat/Update, 0x02: Command, 0x03: ACK, 0x04: MainsAlert
    uint8_t seq;       // Sequence number
    uint8_t relay;     // 0 or 1
    uint8_t wall_sw;   // 0 or 1
    uint8_t mains;     // 0 or 1
    int8_t  rssi;      // Signal strength
    uint8_t padding[9];
};

// --- Function Prototypes ---
void send_packet(uint8_t type, uint8_t seq);
void handle_hardware();
void find_gateway();

/**
 * ESP-NOW RECV CALLBACK
 */
void on_data_recv(uint8_t *mac, uint8_t *incomingData, uint8_t len) {
    if (len < sizeof(EspNowPacket)) return;
    
    EspNowPacket recv_pkt;
    memcpy(&recv_pkt, incomingData, sizeof(EspNowPacket));
    
    if (recv_pkt.header != HEADER_BYTE) return;

    // Handle Mains Status Broadcast
    if (recv_pkt.type == 0x04) {
        mains_healthy = (recv_pkt.mains == 1);
        
        // If mains fail, immediately kill the relay to save power
        if (!mains_healthy) {
            digitalWrite(RELAY_PIN, HIGH);
        }
        return;
    }

    // Handle Direct Command from Gateway (Home Assistant Override)
    if (recv_pkt.type == 0x02) {
        // Only allow Home Assistant relay control if mains are healthy
        if (mains_healthy) {
            digitalWrite(RELAY_PIN, (recv_pkt.relay == 1) ? LOW : HIGH);
        }
        
        // Send ACK immediately so the gateway knows it succeeded
        send_packet(0x03, recv_pkt.seq);
    }
}

/**
 * SEND BINARY PACKET
 */
void send_packet(uint8_t type, uint8_t seq) {
    EspNowPacket pkt;
    memset(&pkt, 0, sizeof(pkt));
    
    pkt.header = HEADER_BYTE;
    pkt.type = type;
    pkt.seq = seq;
    pkt.relay = (digitalRead(RELAY_PIN) == LOW) ? 1 : 0;
    pkt.wall_sw = (digitalRead(SWITCH_PIN) == LOW) ? 1 : 0;
    pkt.mains = mains_healthy ? 1 : 0;
    pkt.rssi = WiFi.RSSI();

    uint8_t target[6];
    if (is_synced) {
        memcpy(target, gateway_mac, 6);
    } else {
        uint8_t bcast[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
        memcpy(target, bcast, 6);
    }

    esp_now_send(target, (uint8_t *)&pkt, sizeof(pkt));
}

/**
 * GATEWAY DISCOVERY LOGIC
 */
void find_gateway() {
    if (scan_in_progress) {
        int n = WiFi.scanComplete();
        if (n == WIFI_SCAN_RUNNING) return;
        scan_in_progress = false;

        if (n < 0) {
            WiFi.scanDelete();
            return;
        }

        for (int i = 0; i < n; ++i) {
            if (WiFi.SSID(i) == SYNC_SSID) {
                gateway_channel = WiFi.channel(i);
                memcpy(gateway_mac, WiFi.BSSID(i), 6);

                wifi_set_channel(gateway_channel);
                esp_now_add_peer(gateway_mac, ESP_NOW_ROLE_COMBO, gateway_channel, NULL, 0);

                is_synced = true;
                Serial.printf("Synced to Gateway on Channel %d\n", gateway_channel);

                send_packet(0x01, last_seq_num++);
                break;
            }
        }
        WiFi.scanDelete();
        return;
    }

    if (last_gateway_scan != 0 && millis() - last_gateway_scan < GATEWAY_SCAN_INTERVAL_MS) return;

    Serial.println("Scanning for Gateway...");
    WiFi.scanNetworks(true, false);
    scan_in_progress = true;
    last_gateway_scan = millis();
}

/**
 * HARDWARE LOGIC (RELAY & EMERGENCY LED)
 */
void handle_hardware() {
    bool current_switch = digitalRead(SWITCH_PIN);
    
    // Detect physical switch change
    if (current_switch != last_switch_state) {
        delay(50); // Simple debounce
        if (digitalRead(SWITCH_PIN) == current_switch) {
            
            // Switch is Active Low (Pressed/Closed to GND = LOW)
            bool switch_is_on = (current_switch == LOW);
            
            if (mains_healthy) {
                // NORMAL OPERATION: Relay forces to absolute switch position
                digitalWrite(RELAY_PIN, switch_is_on ? LOW : HIGH);
                digitalWrite(LED_PIN, LOW); // Ensure emergency LED is off
            } else {
                // EMERGENCY OPERATION: LED forces to absolute switch position
                digitalWrite(RELAY_PIN, HIGH); // Relay off
                digitalWrite(LED_PIN, switch_is_on ? HIGH : LOW);
            }
            
            // Update Gateway immediately so HA dashboard updates in real-time
            if (is_synced) {
                send_packet(0x01, last_seq_num++);
            }
            last_switch_state = current_switch;
        }
    }
}

void setup() {
    // Disable Serial RX to use GPIO 3 as Input
    Serial.begin(115200, SERIAL_8N1, SERIAL_TX_ONLY);
    
    pinMode(RELAY_PIN, OUTPUT);
    pinMode(LED_PIN, OUTPUT);
    pinMode(SWITCH_PIN, INPUT_PULLUP);
    
    // Initial safe state while the switch input and radio are being initialized.
    digitalWrite(RELAY_PIN, HIGH); // Active Low
    digitalWrite(LED_PIN, LOW);

    WiFi.mode(WIFI_STA);
    WiFi.disconnect();

    if (esp_now_init() != 0) {
        Serial.println("ESP-NOW Init Failed");
        return;
    }

    esp_now_set_self_role(ESP_NOW_ROLE_COMBO);
    esp_now_register_recv_cb(on_data_recv);

    last_switch_state = digitalRead(SWITCH_PIN);

    // Align outputs to the physical latching switch on boot. This preserves the
    // design principle that the wall switch is the absolute state master, even
    // after a node reset or power cycle.
    bool switch_is_on = (last_switch_state == LOW);
    digitalWrite(RELAY_PIN, switch_is_on ? LOW : HIGH);
    digitalWrite(LED_PIN, LOW);
}

void loop() {
    // 1. Always prioritize physical switch response
    handle_hardware();

    // 2. Ensure we are synced to a gateway
    if (!is_synced) {
        find_gateway();
    }

    // 3. Heartbeat (Every 30 seconds)
    if (is_synced && (millis() - last_heartbeat > 30000)) {
        send_packet(0x01, last_seq_num++);
        last_heartbeat = millis();
    }

    delay(10);
}