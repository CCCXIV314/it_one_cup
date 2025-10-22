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
REDIS_MAXLEN = getattr(settings, "REDIS_MAXLEN", 10000)
REDIS = redis.from_url(getattr(settings, "REDIS_URL", "redis://localhost:6379"), decode_responses=True)

async def ingest_transaction(tx: TransactionCreate, db: AsyncSession):
    """
    Асинхронный приём транзакции:
    - валидация
    - проверка дубликата (DB)
    - idempotent insert (create_transaction должен делать ON CONFLICT DO NOTHING)
    - push в Redis Stream (если ещё не в стриме), с помощью Redis Set для дешевого дедупа
    Возвращает dict с id, correlation_id и статусом.
    """
    correlation_id = tx.correlation_id or str(uuid.uuid4())
    logger.info("Ingesting transaction", extra={"correlation_id": correlation_id, "tx_id": tx.id})

    # first, persist transaction to DB (idempotent upsert inside create_transaction)
    try:
        await create_transaction(db, tx, correlation_id)
    except Exception as e:
        logger.exception("DB insert failed", extra={"tx_id": tx.id, "correlation_id": correlation_id, "error": str(e)})
        raise HTTPException(status_code=500, detail="DB error creating transaction")

    # Check duplicate in DB (idempotency)
    existing = await get_transaction(db, tx.id)
    if existing:
        # already exist — return 409 with correlation id of existing if stored
        raise HTTPException(status_code=409, detail="Duplicate transaction")

    # compose payload
    payload = json.dumps(tx.dict(), default=str)
    # Lua script: check set, if not present then XADD and SADD atomically
    lua = """
    local in_set = redis.call('SISMEMBER', KEYS[2], ARGV[1])
    if in_set == 1 then
        return 0
    else
        redis.call('XADD', KEYS[1], '*', 'tx_id', ARGV[1], 'correlation_id', ARGV[2], 'payload', ARGV[3])
        redis.call('SADD', KEYS[2], ARGV[1])
        return 1
    end
    """
    try:
        res = await REDIS.eval(lua, 2, REDIS_STREAM_KEY, REDIS_INSTREAM_SET, tx.id, correlation_id, payload)
        if res == 1:
            logger.info("Transaction queued to redis stream", extra={"correlation_id": correlation_id, "tx_id": tx.id})
        else:
            logger.info("Transaction already present in dedup set; skipping enqueue", extra={"correlation_id": correlation_id, "tx_id": tx.id})
    except Exception as e:
        logger.exception("Failed to push transaction to redis stream", extra={"error": str(e), "tx_id": tx.id})
        # We do not delete the DB record; raise 503 so caller can retry
        raise HTTPException(status_code=503, detail="Temporary error queuing transaction")

    return {"id": tx.id, "correlation_id": correlation_id, "status": "queued"}