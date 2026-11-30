import ssl

import pytest

from notification.domain.enums import NotificationChannel
from notification.infrastructure.providers import smtp as smtp_module
from notification.infrastructure.providers.smtp import SmtpEmailProvider, SmtpSettings
from tests.support import build_delivery_request
from tests.support.smtp import (
    CertificateRejectingSmtpClient,
    RecordingSmtpClient,
    TimeoutSmtpClient,
)


async def test_smtp_provider_sends_email(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(smtp_module.smtplib, "SMTP", RecordingSmtpClient)
    provider = SmtpEmailProvider(
        SmtpSettings(
            host="smtp.example.test",
            port=587,
            sender="noreply@example.test",
            username="mailer",
            password="secret",
            use_tls=True,
        )
    )

    result = await provider.send(
        build_delivery_request(
            channel=NotificationChannel.EMAIL,
            recipient="user@example.test",
            subject="Your code",
        )
    )

    client = RecordingSmtpClient.last_instance
    assert client is not None
    assert result.provider == "smtp"
    assert client.host == "smtp.example.test"
    assert client.port == 587
    assert client.timeout == 10.0
    assert client.tls_context is not None
    assert client.tls_context.verify_mode == ssl.CERT_REQUIRED
    assert client.tls_context.check_hostname is True
    assert client.events == ["tls", "login", "send"]
    assert client.tls_started is True
    assert client.login_credentials == ("mailer", "secret")
    assert client.message is not None
    assert client.message["From"] == "noreply@example.test"
    assert client.message["To"] == "user@example.test"
    assert client.message["Subject"] == "Your code"


async def test_smtp_provider_supports_custom_timeout_and_explicit_plaintext(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(smtp_module.smtplib, "SMTP", RecordingSmtpClient)
    # Existing positional settings remain valid; timeout is appended.
    settings = SmtpSettings("mailpit", 1025, "sender@example.test", None, None, False, 3.5)
    await SmtpEmailProvider(settings).send(
        build_delivery_request(channel=NotificationChannel.EMAIL)
    )
    client = RecordingSmtpClient.last_instance
    assert client is not None
    assert client.timeout == 3.5
    assert not client.tls_started
    assert client.login_credentials is None
    assert client.events == ["send"]


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("inf"), float("nan")])
def test_smtp_settings_reject_invalid_timeout(timeout: float) -> None:
    with pytest.raises(ValueError, match="finite and positive"):
        SmtpSettings("smtp.example.test", 587, "sender@example.test", timeout_seconds=timeout)


async def test_smtp_certificate_failure_never_authenticates_or_sends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(smtp_module.smtplib, "SMTP", CertificateRejectingSmtpClient)
    settings = SmtpSettings("smtp.example.test", 587, "sender@example.test", "user", "secret")
    with pytest.raises(ssl.SSLCertVerificationError):
        await SmtpEmailProvider(settings).send(
            build_delivery_request(channel=NotificationChannel.EMAIL)
        )
    client = RecordingSmtpClient.last_instance
    assert client is not None
    assert client.events == ["tls"]
    assert client.login_credentials is None
    assert client.message is None


async def test_smtp_timeout_is_propagated_without_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(smtp_module.smtplib, "SMTP", TimeoutSmtpClient)
    settings = SmtpSettings("smtp.example.test", 587, "sender@example.test")
    with pytest.raises(TimeoutError):
        await SmtpEmailProvider(settings).send(
            build_delivery_request(channel=NotificationChannel.EMAIL)
        )
    client = RecordingSmtpClient.last_instance
    assert client is not None
    assert client.events == ["tls", "send"]
