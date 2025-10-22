# api/logs.py
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import JSONResponse
from app.services.loki_client import LokiClient
from app.core.config import settings # LOGS_DEFAULT_LIMIT, LOGS_MAX_LIMIT

router = APIRouter()
loki = LokiClient()

@router.get("/api/logs")
async def get_logs(query: str = Query(..., description="Loki LogQL query"),
                   limit: int = Query(settings.LOGS_DEFAULT_LIMIT),
                   cursor: str = Query(None),
                   start: int = Query(None, description="start epoch ms"),
                   end: int = Query(None, description="end epoch ms")):
    if limit <= 0:
        limit = settings.LOGS_DEFAULT_LIMIT
    if limit > settings.LOGS_MAX_LIMIT:
        limit = settings.LOGS_MAX_LIMIT
    try:
        resp = await loki.query_range(query=query, start=start, end=end, limit=limit, cursor=cursor)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Log backend error: {e}")
    # Normalize response
    return JSONResponse(content={
        "logs": resp.get("logs", []),
        "cursor": resp.get("cursor", None),
        "meta": {"count": len(resp.get("logs", []))}
    })