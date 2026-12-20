"""Send HTML email over SMTP. Credentials come from env (SMTP_*)."""
from __future__ import annotations

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send(to: list[str], subject: str, html: str, dry_run: bool | None = None) -> bool:
    if dry_run is None:
        dry_run = os.environ.get("HARNESS_DRY_RUN") == "1"
    if not to:
        print(f"[mail] no recipients for: {subject}")
        return False
    if dry_run:
        print(f"[mail:dry-run] to={to} subject={subject} ({len(html)} chars)")
        return False
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    pw = os.environ.get("SMTP_PASSWORD")
    sender = os.environ.get("SMTP_FROM", user)

    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, sender, ", ".join(to)
    msg.attach(MIMEText(html, "html", "utf-8"))
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.starttls()
        if user:
            s.login(user, pw)
        s.sendmail(sender, to, msg.as_string())
    return True
