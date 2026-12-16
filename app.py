from flask import Flask, request, jsonify, render_template
from plyer import notification
import re, json, os
from datetime import datetime

app = Flask(__name__)

CONFIG_FILE = "config.json"
MESSAGES = []        # लाइव डैशबोर्ड के लिए स्टोर

def load_target():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return json.load(f).get("target", "")
    return ""

def save_target(number):
    with open(CONFIG_FILE, "w") as f:
        json.dump({"target": number}, f)

TARGET_NUMBER = load_target()

def extract_otp(text):
    match = re.search(r'\b\d{4,8}\b', text)
    return match.group(0) if match else None

@app.route("/")
def index():
    return render_template("index.html", target=TARGET_NUMBER)

@app.route("/set_number", methods=["POST"])
def set_number():
    global TARGET_NUMBER
    data = request.get_json()
    number = str(data.get("number", "")).strip()
    TARGET_NUMBER = number
    save_target(number)
    return jsonify({"status": "ok", "target": TARGET_NUMBER})

@app.route("/messages")
def get_messages():
    # सिर्फ आखिरी 50 मैसेज भेजो
    return jsonify(MESSAGES[-50:])

@app.route("/clear", methods=["POST"])
def clear_messages():
    MESSAGES.clear()
    return jsonify({"status": "cleared"})

@app.route("/sms", methods=["POST"])
def receive_sms():
    data = request.get_json(silent=True) or {}
    sender = str(data.get("from", "")).strip()
    body   = str(data.get("body", ""))
    time_s = str(data.get("time", ""))

    if not TARGET_NUMBER or sender != TARGET_NUMBER:
        return jsonify({"status": "ignored"}), 202

    otp = extract_otp(body)
    entry = {
        "from": sender,
        "body": body,
        "otp": otp,
        "time": time_s or datetime.now().strftime("%H:%M:%S"),
        "received_at": datetime.now().strftime("%H:%M:%S"),
    }
    MESSAGES.append(entry)

    # डेस्कटॉप नोटिफिकेशन
    title = f"📩 {sender} से नया मैसेज"
    message = f"🔑 OTP: {otp}\n\n{body}" if otp else body
    notification.notify(title=title, message=message,
                        app_name="SMS → Desktop", timeout=15)

    print(f"[{entry['received_at']}] {sender}: {body} | OTP={otp}")
    return jsonify({"status": "success", "otp": otp}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
