// Board: LOLIN(WEMOS) D1 mini. Libraries: PubSubClient, ArduinoJson, Adafruit SHT31
// SHT30: VCC->3V3, GND, SCL->D1, SDA->D2.  MH-Z19C: Vin->5V, GND, TX->D5, RX->D6
#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Adafruit_SHT31.h>
#include <SoftwareSerial.h>
#include <time.h>
const char *SSID="YOUR_WIFI", *PASS="YOUR_PASSWORD", *BROKER="192.168.1.10", *ID="FACET-001";
WiFiClient net; PubSubClient mqtt(net); Adafruit_SHT31 sht; SoftwareSerial mhz(D5, D6);
unsigned long last=0;

int readCO2() {
  byte cmd[9]={0xFF,0x01,0x86,0,0,0,0,0,0x79}, r[9];
  while (mhz.available()) mhz.read();
  mhz.write(cmd,9);
  if (mhz.readBytes(r,9)!=9 || r[0]!=0xFF || r[1]!=0x86) return -1;
  byte sum=0; for (int i=1;i<8;i++) sum+=r[i];
  return (byte)(0xFF-sum+1)==r[8] ? r[2]*256+r[3] : -1;
}
void setup() {
  Serial.begin(115200); mhz.begin(9600);
  if (!sht.begin(0x44)) Serial.println("SHT30 not found");
  WiFi.begin(SSID,PASS); mqtt.setServer(BROKER,1883);
  configTime(0,0,"pool.ntp.org");
}
void loop() {
  if (WiFi.status()!=WL_CONNECTED) { delay(500); return; }
  if (!mqtt.connected() && !mqtt.connect(ID)) { delay(2000); return; }
  mqtt.loop();
  if (millis()<60000 || millis()-last<2000) return;   // 60 s CO2 warm-up, then every 2 s
  last=millis();
  int co2=readCO2(); float t=sht.readTemperature(), h=sht.readHumidity();
  if (co2<0 || isnan(t) || isnan(h)) { Serial.println("Sensor read failed"); return; }
  JsonDocument d;
  d["device_id"]=ID; d["co2"]=co2; d["temperature"]=t; d["humidity"]=h; d["timestamp"]=(long)time(nullptr);
  char out[200]; serializeJson(d,out);
  char topic[48]; snprintf(topic,sizeof(topic),"facet/%s/readings",ID);
  mqtt.publish(topic,out);
}
