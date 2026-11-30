import ssl
from email.message import EmailMessage
from types import TracebackType


class RecordingSmtpClient:
    last_instance: "RecordingSmtpClient | None" = None

    def __init__(self, host: str, port: int, *, timeout: float) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.tls_started = False
        self.tls_context: ssl.SSLContext | None = None
        self.events: list[str] = []
        self.login_credentials: tuple[str, str] | None = None
        self.message: EmailMessage | None = None
        RecordingSmtpClient.last_instance = self

    def __enter__(self) -> "RecordingSmtpClient":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def starttls(self, *, context: ssl.SSLContext) -> None:
        self.tls_started = True
        self.tls_context = context
        self.events.append("tls")

    def login(self, username: str, password: str) -> None:
        self.events.append("login")
        self.login_credentials = (username, password)

    def send_message(self, message: EmailMessage) -> None:
        self.events.append("send")
        self.message = message


class CertificateRejectingSmtpClient(RecordingSmtpClient):
    def starttls(self, *, context: ssl.SSLContext) -> None:
        super().starttls(context=context)
        raise ssl.SSLCertVerificationError("Synthetic certificate rejection")


class TimeoutSmtpClient(RecordingSmtpClient):
    def send_message(self, message: EmailMessage) -> None:
        self.events.append("send")
        raise TimeoutError("Synthetic socket timeout")
