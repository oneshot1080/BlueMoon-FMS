from email.message import EmailMessage

import aiosmtplib

from app.modules.reporting.application.ports import EmailSenderPort


class SmtpMailAdapter(EmailSenderPort):
    """Send reminder emails via SMTP using credentials from Docker Secrets."""

    def __init__(self, *, host: str, port: int, from_email: str, password: str | None) -> None:
        self._host = host
        self._port = port
        self._from_email = from_email
        self._password = password

    async def send_email(self, *, to_email: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self._from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        await aiosmtplib.send(
            msg,
            hostname=self._host,
            port=self._port,
            username=self._from_email if self._password else None,
            password=self._password,
            start_tls=(self._port == 587),
            timeout=10,
        )
