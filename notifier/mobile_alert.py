import json
import os
from urllib import request


def send_mobile_alert(target: str, alert_id: str, risk_level: str, ack_token: str) -> bool:
    webhook = os.getenv("MOBILE_WEBHOOK_URL", "").strip()
    payload = {
        "target": target,
        "alert_id": alert_id,
        "risk_level": risk_level,
        "ack_token": ack_token,
    }
    if not webhook:
        print(f"[MOBILE-STUB] queued alert={alert_id} level={risk_level} target={target}")
        return True

    req = request.Request(
        webhook,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=5) as resp:
        return 200 <= resp.status < 300