# api/metrics.py
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import JSONResponse
from app.services.prom_client import PromClient

router = APIRouter()
prom = PromClient()

@router.get("/api/metrics")
async def metrics_query(query: str = Query(..., description="PromQL"),
                        start: float = Query(None),
                        end: float = Query(None),
                        step: float = Query(None)):
    try:
        if start is not None and end is not None and step is not None:
            data = await prom.query_range(promql=query, start=start, end=end, step=step)
        else:
            data = await prom.query(query)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Metrics backend error: {e}")
    return JSONResponse(content=data)
