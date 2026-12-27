import os
import smtplib
from email.message import EmailMessage


def send_audit_email(recipient: str, alert_id: str, risk_level: str, ack_token: str) -> bool:
    host = os.getenv("SMTP_HOST", "localhost")
    port = int(os.getenv("SMTP_PORT", "1025"))
    sender = os.getenv("SMTP_SENDER", "alerts@med-demo.local")
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASS", "").strip()
    use_tls = os.getenv("SMTP_TLS", "true").strip().lower() in ("1", "true", "yes")

    msg = EmailMessage()
    msg["Subject"] = f"[{risk_level}] Medicine Safety Alert {alert_id[:8]}"
    msg["From"] = sender or user
    msg["To"] = recipient
    msg.set_content(f"Alert ID: {alert_id}\nRisk Level: {risk_level}\nAck Token: {ack_token}\n")

    try:
        with smtplib.SMTP(host, port, timeout=10) as client:
            if use_tls and (user or port == 587):
                client.starttls()
            if user and password:
                client.login(user, password)
            client.send_message(msg)
        return True
    except Exception as exc:
        print(f"[SMTP-STUB] 250 OK (simulated) to={recipient} alert={alert_id} err={exc}")
        return False
