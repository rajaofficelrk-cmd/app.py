from flask import Flask, request, jsonify, render_template
import re, os, json, sqlite3
from datetime import datetime

app = Flask(__name__)

DB = "sms_data.db"
TARGET_FILE = "target_number.json"

# ---------- डेटाबेस इनिशियलाइज़ ----------
def init_db():
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT,
            body TEXT,
            otp TEXT,
            source TEXT,          -- 'sms' या 'notification'
            app_name TEXT,        -- WhatsApp, Messages आदि
            received_at TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

# ---------- टारगेट नंबर ----------
def load_target():
    if os.path.exists(TARGET_FILE):
        with open(TARGET_FILE) as f:
            return json.load(f).get("target", "")
    return ""

def save_target(number):
    with open(TARGET_FILE, "w") as f:
        json.dump({"target": number}, f)

TARGET_NUMBER = load_target()

# ---------- OTP एक्सट्रैक्शन ----------
def extract_otp(text):
    """4-8 अंकों का OTP निकालने की कोशिश (सामान्य पैटर्न)"""
    match = re.search(r'\b\d{4,8}\b', text)
    return match.group(0) if match else None

# ---------- रूट्स ----------
@app.route("/")
def index():
    return render_template("index.html", target=TARGET_NUMBER)

@app.route("/set_number", methods=["POST"])
def set_number():
    global TARGET_NUMBER
    data = request.get_json()
    TARGET_NUMBER = str(data.get("number", "")).strip()
    save_target(TARGET_NUMBER)
    return jsonify({"status": "ok", "target": TARGET_NUMBER})

@app.route("/messages")
def get_messages():
    conn = sqlite3.connect(DB)
    rows = conn.execute(
        "SELECT sender, body, otp, source, app_name, received_at "
        "FROM messages ORDER BY id DESC LIMIT 100"
    ).fetchall()
    conn.close()
    return jsonify([{
        "sender": r[0], "body": r[1], "otp": r[2],
        "source": r[3], "app_name": r[4], "received_at": r[5]
    } for r in rows])

@app.route("/clear", methods=["POST"])
def clear_messages():
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM messages")
    conn.commit()
    conn.close()
    return jsonify({"status": "cleared"})

# ---------- मुख्य वेबहुक (SMS + Notification दोनों) ----------
@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True) or {}

    # SmsForwarder अलग-अलग फ़ील्ड भेज सकता है — सबको हैंडल करो
    sender   = str(data.get("from") or data.get("sender") or "").strip()
    body     = str(data.get("body") or data.get("content") or data.get("text") or "")
    app_name = str(data.get("app") or data.get("app_name") or "").strip()
    source   = "notification" if app_name else "sms"
    time_s   = str(data.get("time") or datetime.now().strftime("%H:%M:%S"))

    # नंबर मैच नहीं तो चुपचाप इग्नोर
    if not TARGET_NUMBER or sender != TARGET_NUMBER:
        return jsonify({"status": "ignored", "reason": "number not matched"}), 202

    otp = extract_otp(body)

    conn = sqlite3.connect(DB)
    conn.execute(
        "INSERT INTO messages (sender, body, otp, source, app_name, received_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (sender, body, otp, source, app_name, time_s)
    )
    conn.commit()
    conn.close()

    print(f"[{time_s}] {source.upper()} | {app_name or 'SMS'} | {sender}: {body} | OTP={otp}")
    return jsonify({"status": "success", "otp": otp}), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
