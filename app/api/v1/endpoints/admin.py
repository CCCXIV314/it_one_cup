from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, StreamingResponse
from typing import AsyncGenerator, Optional, Dict, Any, List
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.transaction import Transaction
from sqlalchemy import select
import csv
import io
import json
import redis.asyncio as redis

router = APIRouter()

@router.get("")
@router.get("/")
async def admin_index():
    return FileResponse("app/static/index.html")

@router.get("/transactions")
def admin_transactions():
    return FileResponse("app/static/transactions.html")

@router.get("/rules")
def admin_rules():
    return FileResponse("app/static/rules.html")

@router.get("/metrics")
def admin_metrics():
    return FileResponse("app/static/metrics.html")

def _csv_header() -> List[str]:
    return [
        "id",
        "correlation_id",
        "status",
        "created_at",
        "processed_at",
        "from_account",
        "to_account",
        "amount",
        "type",
        "merchant_category",
        "location",
        "device_used",
        "ip_address",
        "device_hash",
    ]

def _row_from_payload(payload: Dict[str, Any], meta: Dict[str, Any]) -> List[Any]:
    return [
        meta.get("id"),
        meta.get("correlation_id"),
        meta.get("status"),
        meta.get("created_at"),
        meta.get("processed_at"),
        payload.get("from_account"),
        payload.get("to_account"),
        payload.get("amount"),
        payload.get("type") or payload.get("transaction_type"),
        payload.get("merchant_category"),
        payload.get("location"),
        payload.get("device_used"),
        payload.get("ip_address"),
        payload.get("device_hash"),
    ]

async def _export_db_csv(limit: int) -> AsyncGenerator[str, None]:
    wrote_header = False
    batch = 500
    offset = 0
    async with AsyncSessionLocal() as session:
        while offset < limit:
            q = (
                select(Transaction)
                .order_by(Transaction.created_at.asc(), Transaction.tx_id.asc())
                .offset(offset)
                .limit(min(batch, max(0, limit - offset)))
            )
            res = await session.execute(q)
            rows = res.scalars().all()
            if not rows:
                break
            buf = io.StringIO()
            writer = csv.writer(buf)
            if not wrote_header:
                writer.writerow(_csv_header())
                wrote_header = True
            for r in rows:
                payload = r.payload or {}
                meta = {
                    "id": getattr(r, "tx_id", None),
                    "correlation_id": getattr(r, "correlation_id", None),
                    "status": getattr(r, "status", None),
                    "created_at": getattr(r, "created_at", None),
                    "processed_at": getattr(r, "processed_at", None),
                }
                writer.writerow(_row_from_payload(payload, meta))
                offset += 1
            chunk = buf.getvalue()
            if chunk:
                yield chunk
            if len(rows) < batch:
                break

async def _export_redis_csv(limit: int) -> AsyncGenerator[str, None]:
    client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    last_id = "-"
    sent = 0
    page = 500
    # Всегда отдаем строку заголовка, даже если стрим пуст
    header_buf = io.StringIO()
    csv.writer(header_buf).writerow(_csv_header())
    header_chunk = header_buf.getvalue()
    if header_chunk:
        yield header_chunk
    try:
        while sent < limit:
            # XRANGE stream from last_id (exclusive) to + with COUNT
            # redis-py: xrange(name, min='-', max='+', count=None)
            entries = await client.xrange(settings.STREAM_KEY, min=last_id, max="+", count=page)
            if not entries:
                break
            buf = io.StringIO()
            writer = csv.writer(buf)
            for msg_id, fields in entries:
                payload_raw = fields.get("payload") or fields.get("data") or "{}"
                try:
                    payload = json.loads(payload_raw)
                except Exception:
                    payload = {}
                meta = {
                    "id": fields.get("tx_id") or payload.get("id"),
                    "correlation_id": fields.get("correlation_id") or payload.get("correlation_id"),
                    "status": "queued",
                    "created_at": None,
                    "processed_at": None,
                }
                writer.writerow(_row_from_payload(payload, meta))
                sent += 1
                last_id = msg_id
                if sent >= limit:
                    break
            chunk = buf.getvalue()
            if chunk:
                yield chunk
            if len(entries) < page:
                break
    finally:
        try:
            await client.aclose()
        except Exception:
            pass

@router.get("/export/csv")
async def export_csv(source: str = Query("db", description="db|redis"), limit: int = Query(10000)):
    filename = f"transactions_{source}.csv"
    headers = {"Content-Disposition": f"attachment; filename={filename}"}
    if source == "redis":
        return StreamingResponse(_export_redis_csv(limit), media_type="text/csv", headers=headers)
    # default: db
    return StreamingResponse(_export_db_csv(limit), media_type="text/csv", headers=headers)