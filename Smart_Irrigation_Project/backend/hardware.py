# backend/hardware.py
from flask import Blueprint, request, jsonify
import datetime
from database import insert_data, log_water_usage, get_setting, log_notification, set_setting

hardware_bp = Blueprint("hardware", __name__)

# Store latest sensor data
latest_data = {
    "timestamp": None,
    "soil_moisture": None,
    "temperature": None,
    "humidity": None,
    "pump_status": "OFF"
}

# Endpoint 1: Receive sensor data (from NodeMCU later, now just test via POST)
@hardware_bp.route("/api/hardware/read", methods=["POST"])
def read_sensor():
    data = request.get_json(silent=True) or {}
    now_ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    # Ingest readings
    soil = data.get("soil_moisture")
    temp = data.get("temperature")
    hum = data.get("humidity")

    # Load control settings
    try:
        threshold = float(get_setting("moisture_threshold", "500") or 500)
    except Exception:
        threshold = 500
    auto_mode = (get_setting("auto_mode", "false") == "true")

    # Decide pump action
    desired = "OFF"
    try:
        soil_val = float(soil) if soil is not None else None
        if auto_mode and soil_val is not None and soil_val < threshold:
            desired = "ON"
    except Exception:
        desired = "OFF"

    # Update latest cache
    latest_data["timestamp"] = now_ts
    latest_data["soil_moisture"] = soil
    latest_data["temperature"] = temp
    latest_data["humidity"] = hum
    latest_data["pump_status"] = desired
    try:
        set_setting("last_pump_status", desired)
    except Exception:
        pass

    # Persist sensor row to DB
    insert_data({
        "timestamp": now_ts,
        "soil_moisture": soil,
        "temperature": temp,
        "humidity": hum,
        "pump_status": desired,
    })

    # Log notification and water usage if pump is ON
    if desired == "ON":
        try:
            log_water_usage(now_ts, 2.0)
        except Exception:
            pass
        try:
            log_notification("Pump turned ON by hardware", "info", now_ts)
        except Exception:
            pass

    return jsonify({
        "status": "received",
        "desired_action": desired,
        "threshold": threshold,
        "auto_mode": auto_mode,
    })

# Endpoint 2: Get latest status
@hardware_bp.route("/api/hardware/status", methods=["GET"])
def get_status():
    return jsonify(latest_data)

# Endpoint 3: Manually toggle pump
@hardware_bp.route("/api/hardware/pump", methods=["POST"])
def control_pump():
    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "")).upper()  # "ON" or "OFF"
    if action not in ("ON", "OFF"):
        return jsonify({"error": "Invalid action"}), 400
    latest_data["pump_status"] = action
    try:
        set_setting("last_pump_status", action)
    except Exception:
        pass
    try:
        log_notification(f"Pump manually turned {action}", "info")
    except Exception:
        pass
    return jsonify({"status": "pump updated", "pump_status": action})


# Optional: allow device to poll desired command when running in pull mode
@hardware_bp.route("/api/hardware/command", methods=["GET"])
def get_command():
    try:
        threshold = float(get_setting("moisture_threshold", "500") or 500)
    except Exception:
        threshold = 500
    auto_mode = (get_setting("auto_mode", "false") == "true")
    return jsonify({
        "action": latest_data.get("pump_status", "OFF"),
        "threshold": threshold,
        "auto_mode": auto_mode,
    })
