import abc
import asyncio
import json
import logging
import ssl
import smtplib
import urllib.request
from email.message import EmailMessage
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmailSender(abc.ABC):
    @abc.abstractmethod
    async def send_email(self, to_email: str, subject: str, body: str) -> None:
        """Sends an email message to the target recipient."""
        pass


class ConsoleEmailSender(EmailSender):
    """Dev/Test email sender that logs to console without network dispatch."""

    async def send_email(self, to_email: str, subject: str, body: str) -> None:
        logger.info(
            f"[CONSOLE EMAIL] To: {to_email} | Subject: {subject} | Body: {body}"
        )


class SmtpEmailSender(EmailSender):
    """Sends real email over SMTP with TLS (Python's smtplib)."""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        from_email: Optional[str] = None,
        use_tls: Optional[bool] = None,
        timeout: float = 10.0,
    ):
        self.host = host or settings.SMTP_HOST
        self.port = port or settings.SMTP_PORT
        self.user = user or settings.SMTP_USER
        self.password = password or settings.SMTP_PASSWORD
        self.from_email = from_email or settings.SMTP_FROM
        self.use_tls = use_tls if use_tls is not None else settings.SMTP_USE_TLS
        self.timeout = timeout

    def _send_sync(self, to_email: str, subject: str, body: str) -> None:
        if not self.use_tls:
            raise ValueError(
                "Plaintext SMTP transmission is refused: TLS (STARTTLS) is required."
            )

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.from_email
        msg["To"] = to_email
        msg.set_content(body)

        context = ssl.create_default_context()
        with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as server:
            server.starttls(context=context)
            if self.user and self.password:
                server.login(self.user, self.password)
            server.send_message(msg)

    async def send_email(self, to_email: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_sync, to_email, subject, body)


class BrevoEmailSender(EmailSender):
    """Sends email through Brevo's HTTPS API (Render's free plan blocks SMTP)."""

    URL = "https://api.brevo.com/v3/smtp/email"

    def _send_sync(self, to_email: str, subject: str, body: str) -> None:
        payload = {
            "sender": {"name": "Mend", "email": settings.EMAIL_FROM},
            "to": [{"email": to_email}],
            "subject": subject,
            "textContent": body,
        }
        request = urllib.request.Request(
            self.URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"api-key": settings.EMAIL_API_KEY, "content-type": "application/json"},
            method="POST",
        )
        # A non-2xx answer raises, so the outbox retries it.
        with urllib.request.urlopen(request, timeout=10):
            pass

    async def send_email(self, to_email: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_sync, to_email, subject, body)


def get_email_sender() -> EmailSender:
    """Factory returning configured email sender."""
    if settings.EMAIL_PROVIDER == "smtp":
        return SmtpEmailSender()
    if settings.EMAIL_PROVIDER == "brevo":
        return BrevoEmailSender()
    return ConsoleEmailSender()

