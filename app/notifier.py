from __future__ import annotations

import json
import smtplib
from collections.abc import Iterable
from email.message import EmailMessage
from urllib import request

from app.rule_engine import AlertEvent
from app.settings import AppConfig


class Notifier:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def notify(self, events: Iterable[AlertEvent], report_path: str | None = None) -> None:
        events = list(events)
        if not events:
            return

        body = self._build_message(events, report_path)
        self._send_webhook(body)
        self._send_email(body)

    def _build_message(self, events: list[AlertEvent], report_path: str | None) -> str:
        lines = ["Log alert triggered:"]
        for event in events:
            lines.append(f"- [{event.severity}] {event.rule_name}: {event.message}")
        if report_path:
            lines.append(f"Report: {report_path}")
        return "\n".join(lines)

    def _send_email(self, body: str) -> None:
        smtp = self.config.smtp
        if not (smtp.host and smtp.sender and smtp.recipients):
            print(body)
            return

        msg = EmailMessage()
        msg["Subject"] = "Log Alert Notification"
        msg["From"] = smtp.sender
        msg["To"] = ", ".join(smtp.recipients)
        msg.set_content(body)

        with smtplib.SMTP(smtp.host, smtp.port, timeout=10) as server:
            if smtp.use_tls:
                server.starttls()
            if smtp.username:
                server.login(smtp.username, smtp.password)
            server.send_message(msg)

    def _send_webhook(self, body: str) -> None:
        webhook = self.config.webhook
        if not (webhook.enabled and webhook.url):
            return

        payload = json.dumps({"text": body}).encode("utf-8")
        req = request.Request(
            webhook.url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req, timeout=webhook.timeout):
            return
