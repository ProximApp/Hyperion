from fastapi import status
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class UnexpectedErrorMiddleware:
    """
    Answer with a 500 when an unexpected exception is raised.

    Starlette already does so, but outside of all the other middlewares: its response lacks the CORS headers.
    Browsers then hide the response from the client, which believes that Hyperion can not be reached.

    This middleware should be added before `CORSMiddleware`, in order to be wrapped by it.
    The exception is raised again for Starlette to log it.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_and_remember(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_and_remember)
        except Exception:
            if not response_started:
                response = JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={"detail": "Internal Server Error"},
                )
                await response(scope, receive, send)
            raise
