import asyncio
import math
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage

from notification.application.contracts.providers import NotificationProvider
from notification.application.dto import DeliveryRequest, DeliveryResult


@dataclass(frozen=True, slots=True)
class SmtpSettings:
    host: str
    port: int
    sender: str
    username: str | None = None
    password: str | None = None
    use_tls: bool = True
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("SMTP timeout_seconds must be finite and positive")


class SmtpEmailProvider(NotificationProvider):
    def __init__(self, settings: SmtpSettings) -> None:
        self._settings = settings

    async def send(self, request: DeliveryRequest) -> DeliveryResult:
        await asyncio.to_thread(self._send_sync, request)
        return DeliveryResult(provider="smtp")

    def _send_sync(self, request: DeliveryRequest) -> None:
        message = EmailMessage()
        message["From"] = self._settings.sender
        message["To"] = request.recipient
        message["Subject"] = request.message.subject or ""
        message.set_content(request.message.body)
        with smtplib.SMTP(
            self._settings.host,
            self._settings.port,
            timeout=self._settings.timeout_seconds,
        ) as client:
            if self._settings.use_tls:
                client.starttls(context=ssl.create_default_context())
            if self._settings.username is not None:
                client.login(self._settings.username, self._settings.password or "")
            client.send_message(message)
