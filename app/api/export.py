# api/export.py
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import StreamingResponse
from app.services.loki_client import LokiClient
import csv
import io
import json

router = APIRouter()
loki = LokiClient()

async def _export_csv_generator(query: str, max_rows: int):
    page_cursor = None
    rows_sent = 0
    while rows_sent < max_rows:
        resp = await loki.query_range(query=query, limit=500, cursor=page_cursor)
        logs = resp.get("logs", [])
        if not logs:
            break
        buf = io.StringIO()
        writer = csv.writer(buf)
        for l in logs:
            writer.writerow([l.get("ts"), l.get("labels"), l.get("msg")])
            rows_sent += 1
            if rows_sent >= max_rows:
                break
        data = buf.getvalue()
        if data:
            yield data
        # If no more logs, break
        if len(logs) < 500:
            break
        # advance cursor simple approach: rely on loki client returned structure
        page_cursor = resp.get("cursor")
        if not page_cursor:
            break

async def _export_json_generator(query: str, max_rows: int):
    page_cursor = None
    rows_sent = 0
    while rows_sent < max_rows:
        resp = await loki.query_range(query=query, limit=500, cursor=page_cursor)
        logs = resp.get("logs", [])
        if not logs:
            break
        for l in logs:
            yield json.dumps(l) + "\n"
            rows_sent += 1
            if rows_sent >= max_rows:
                break
        page_cursor = resp.get("cursor")
        if not page_cursor:
            break

@router.get("/api/export/logs")
async def export_logs(query: str = Query(...), fmt: str = Query("csv")):
    max_rows = 20000  # hard limit
    if fmt == "csv":
        return StreamingResponse(_export_csv_generator(query, max_rows), media_type="text/csv")
    else:
        return StreamingResponse(_export_json_generator(query, max_rows), media_type="application/json")