import uuid
import json
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
import redis.asyncio as redis

from app.schemas.transaction import TransactionCreate
from app.crud.transaction import create_transaction, get_transaction
from app.utils.logger import logger

REDIS_STREAM_KEY = getattr(settings, "STREAM_KEY", "transactions:stream")
REDIS_INSTREAM_SET = "transactions:in_stream"  # set to track tx_ids that are in-stream (dedup helper)
REDIS_MAXLEN = 10000

async def ingest_transaction(tx: TransactionCreate, db: AsyncSession):
    """
    Асинхронный приём транзакции:
    - валидация
    - проверка дубликата (DB)
    - idempotent insert (create_transaction должен делать ON CONFLICT DO NOTHING)
    - push в Redis Stream (если ещё не в стриме), с помощью Redis Set для дешевого дедупа
    Возвращает dict с id, correlation_id и статусом.
    """
    correlation_id = str(uuid.uuid4())
    logger.info("Ingesting transaction", extra={"correlation_id": correlation_id, "tx_id": tx.id})

    # Validation
    if tx.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")
    if tx.timestamp and tx.timestamp > datetime.utcnow():
        raise HTTPException(status_code=400, detail="Timestamp in future")
    if tx.type not in ("transfer", "payment", "withdrawal", "deposit"):
        # поправьте список типов на тот, что у вас в схемах
        raise HTTPException(status_code=400, detail=f"Invalid type: {tx.type}")

    # Check duplicate in DB (idempotency)
    existing = await get_transaction(db, tx.id)
    if existing:
        # already exist — return 409 with correlation id of existing if stored
        raise HTTPException(status_code=409, detail="Duplicate transaction")

    # Persist transaction record (idempotent upsert inside create_transaction)
    await create_transaction(db, tx, correlation_id)

    # Push to Redis Stream with basic dedup via Redis SET 'transactions:in_stream'
    r = redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        # Try to add to the "in_stream" set: if it was added (1) -> we should push.
        added = await r.sadd(REDIS_INSTREAM_SET, tx.id)
        if added:
            # Compose JSON payload
            payload = json.dumps(tx.dict(), default=str)
            # Use XADD with MAXLEN approximation
            await r.xadd(REDIS_STREAM_KEY, {"tx_id": tx.id, "correlation_id": correlation_id, "payload": payload}, maxlen=REDIS_MAXLEN, approximate=True)
            logger.info("Transaction queued to redis stream", extra={"correlation_id": correlation_id, "tx_id": tx.id})
        else:
            # tx already in stream (or someone added it), do nothing; still considered queued
            logger.info("Transaction already present in stream (dedup set)", extra={"correlation_id": correlation_id, "tx_id": tx.id})
    except Exception as e:
        # Failure to push to redis should not drop the DB record; log and surface 503
        logger.exception("Failed to push transaction to redis stream", extra={"error": str(e), "tx_id": tx.id})
        raise HTTPException(status_code=503, detail="Temporary error queuing transaction")

    return {"id": tx.id, "correlation_id": correlation_id, "status": "queued"}