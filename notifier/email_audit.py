import os
import smtplib
from email.message import EmailMessage


def send_audit_email(recipient: str, alert_id: str, risk_level: str, ack_token: str) -> bool:
    host = os.getenv("SMTP_HOST", "localhost")
    port = int(os.getenv("SMTP_PORT", "1025"))
    sender = os.getenv("SMTP_SENDER", "alerts@med-demo.local")

    msg = EmailMessage()
    msg["Subject"] = f"[{risk_level}] Medicine Safety Alert {alert_id[:8]}"
    msg["From"] = sender
    msg["To"] = recipient
    msg.set_content(f"Alert ID: {alert_id}\nRisk Level: {risk_level}\nAck Token: {ack_token}\n")

    try:
        with smtplib.SMTP(host, port, timeout=3) as client:
            client.send_message(msg)
        return True
    except OSError:
        # Keeps local demos running if no SMTP sink is listening yet.
        print(f"[SMTP-STUB] 250 OK (simulated) to={recipient} alert={alert_id}")
        return False