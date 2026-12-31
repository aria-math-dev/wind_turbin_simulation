"""Bound the JSON body before FastAPI decodes it, including streamed requests."""
from fastapi import HTTPException
from starlette.responses import JSONResponse

MAX_BODY = 2_000_000


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)

        length = dict(scope["headers"]).get(b"content-length")
        if length and (not length.isdigit() or len(length) > 10 or int(length) > MAX_BODY):
            return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
        size = 0

        async def bounded():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise HTTPException(413, "Request too large")
            return message

        await self.app(scope, bounded, send)
