from collections.abc import Callable, Coroutine

from fastapi import HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute


class SafeCredentialValidationRoute(APIRoute):
    """Do not echo submitted secrets or arbitrary extra input in validation errors."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Invalid authentication request",
                    headers={"Cache-Control": "no-store"},
                ) from None

        return handle
