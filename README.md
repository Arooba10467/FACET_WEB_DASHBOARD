# FACET

## Install and run (simulated)
    python -m venv venv
    venv\Scripts\activate        # Linux/macOS: source venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py
Data is saved in `facet.db`. The simulator records while a dashboard tab is open.

## Test MQTT without hardware
1. Install Mosquitto and run `mosquitto` (local test).
2. In a second terminal, same folder: `python mqtt_receiver.py`
3. Publish (Linux/macOS or Git Bash):

       mosquitto_pub -t facet/TEST/readings -m '{"device_id":"TEST","co2":1200,"temperature":29,"humidity":65}'

4. Choose **MQTT hardware**. Expected score is 48 (Degraded) and three alerts appear. Test messages are stored as hardware data, so delete `facet.db` afterwards.

## Real hardware
1. For LAN access, give Mosquitto a config with `listener 1883` and `allow_anonymous true` (trusted private network only), and run `mosquitto -c that.conf`.
2. Set Wi-Fi details and your PC's IP as `BROKER` in the firmware, then upload.
3. Run the receiver and dashboard, then choose **MQTT hardware**.
The firmware uses no broker login or TLS. Add both before using a public broker.

## PostgreSQL
Set `DATABASE_URL=postgresql://user:pass@host:5432/facet` for both the dashboard and the receiver.

## Streamlit Community Cloud
1. Push to GitHub and deploy `app.py` at share.streamlit.io.
2. Add `DATABASE_URL = "..."` as a top-level secret pointing to hosted PostgreSQL. Without it, history is lost on restarts.
3. The cloud app does not run the receiver. Run `mqtt_receiver.py` on your PC or a server with the same `DATABASE_URL`.
All visitors share the same data and settings; there is no login.

## Machine learning
- Retrain: `python train_model.py` (writes trained_model.pkl and evaluation_results.json). Notebook: model_training.ipynb (also needs jupyter and matplotlib).
- Open the **Machine learning** page. It uses the latest reading of the selected data source.
- Deploy: upload all new files, keeping the `data/` folder, then reboot the app.
- Wemos readings arrive by MQTT, mqtt_receiver.py stores them as co2, temp, hum, and the page passes the latest to the model in ppm, °C and %RH. No model change is needed, but test it on your own observed labels.
