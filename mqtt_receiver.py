"""Run separately: python mqtt_receiver.py. Subscribes to MQTT and writes to the database."""
import json, logging, os, time
import paho.mqtt.client as mqtt
import store

HOST, PORT = os.getenv("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "facet/+/readings")
logging.basicConfig(level=logging.INFO)

def on_connect(client, userdata, flags, rc, props):
    logging.info("Broker: %s", rc)
    if not rc.is_failure: client.subscribe(TOPIC)

def on_message(client, userdata, msg):
    try:
        d = json.loads(msg.payload)
        co2, t, h = float(d["co2"]), float(d["temperature"]), float(d["humidity"])
        if not (0 < co2 <= 10000 and -40 <= t <= 85 and 0 <= h <= 100):
            raise ValueError("value out of sensor range")
        now = time.time()
        ts = float(d.get("timestamp") or now)
        if abs(now - ts) > 86400: ts = now  # device clock not synced
        store.add("mqtt", str(d["device_id"]), co2, t, h, ts)
    except Exception as e:
        logging.warning("Rejected %r: %s", msg.payload, e)

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
if os.getenv("MQTT_USER"): c.username_pw_set(os.getenv("MQTT_USER"), os.getenv("MQTT_PASSWORD"))
if os.getenv("MQTT_TLS") == "1": c.tls_set()
c.on_connect, c.on_message = on_connect, on_message
c.connect_async(HOST, PORT)
c.loop_start()
while True:
    store.put("heartbeat", {"ts": time.time(), "connected": c.is_connected(), "broker": f"{HOST}:{PORT}"})
    time.sleep(3)
