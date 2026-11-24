"""Bound request bodies even when the API is reached without nginx."""

from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 64 * 1024


class RequestBodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        try:
            content_length = int(request.headers.get("content-length", "0"))
        except ValueError:
            content_length = MAX_BODY_BYTES + 1
        rejected = JSONResponse({"detail": "request_body_too_large"}, status_code=413)
        if content_length > MAX_BODY_BYTES:
            await rejected(scope, receive, send)
            return

        body = bytearray()
        try:
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY_BYTES:
                    await rejected(scope, receive, send)
                    return
                body.extend(chunk)
        except ClientDisconnect:
            return

        replayed = False

        async def bounded_receive() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, bounded_receive, send)
