"""Server-Sent Events endpoint for real-time factory feed (replaces polling)."""
import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from core import subscribe, unsubscribe, user_from_token

router = APIRouter()

KEEPALIVE_SECONDS = 20


@router.get("/events/stream")
async def events_stream(request: Request, token: str = ""):
    """SSE stream. EventSource cannot set headers, so the JWT is passed as
    the `token` query param. Emits a `factory_event` on every backend mutation."""
    await user_from_token(token)  # 401 if invalid/expired
    q = subscribe()

    async def gen():
        try:
            yield "event: ping\ndata: connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=KEEPALIVE_SECONDS)
                    yield f"event: factory_event\ndata: {json.dumps(ev)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    })
