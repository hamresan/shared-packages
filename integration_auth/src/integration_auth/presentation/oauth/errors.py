"""OAuth wire errors with no secret-bearing messages."""


class OAuthRequestError(Exception):
    def __init__(self, code: str, status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
