# api/stream.py
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from app.services.loki_client import LokiClient
from app.core.config import settings # SSE_POLL_INTERVAL_MS

import asyncio
import json
import time

router = APIRouter()
loki = LokiClient()

async def _sse_generator(query: str):
    """
    Simple SSE implemention: poll Loki every SSE_POLL_INTERVAL_MS for new logs.
    Keeps a cursor by tracking last seen timestamp.
    """
    last_ts = int(time.time() * 1000)
    # On first run, fetch a few latest logs to prime the stream
    while True:
        try:
            now_ms = int(time.time() * 1000)
            res = await loki.query_range(query=query, start=last_ts - 1000, end=now_ms, limit=200, direction="FORWARD")
            logs = res.get("logs", [])
            for l in logs:
                # only send logs with ts > last_ts
                if l["ts"] > last_ts:
                    yield f"data: {json.dumps(l)}\n\n"
                    last_ts = max(last_ts, l["ts"])
        except Exception:
            # on error, sleep and continue
            pass
        await asyncio.sleep(settings.SSE_POLL_INTERVAL_MS / 1000.0)

@router.get("/api/logs/stream")
async def logs_stream(request: Request, query: str = None):
    """
    SSE stream of logs. If query not provided, stream all recent logs (not recommended in prod).
    """
    if not query:
        query = '{job="app"}'  # default filter — adjust as needed
    headers = {"Cache-Control": "no-cache"}
    return StreamingResponse(_sse_generator(query), media_type="text/event-stream", headers=headers)