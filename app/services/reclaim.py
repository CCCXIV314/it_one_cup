import asyncio
import json
from typing import List
from datetime import datetime, timedelta, timezone
import redis.asyncio as redis
from app.core.config import settings
from app.crud.transaction import get_transactions
from app.utils.logger import logger
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.transaction import Transaction

REDIS = redis.from_url(getattr(settings, "REDIS_URL", "redis://localhost:6379"), decode_responses=True)
STREAM_KEY = getattr(settings, "STREAM_KEY", "transactions:stream")
INSTREAM_SET = "transactions:in_stream"
MAXLEN = getattr(settings, "REDIS_MAXLEN", 10000)
TTL_SECONDS = getattr(settings, "REDIS_TTL_SECONDS", 259200)  # 3 дня

# Lua script same as ingestion: atomically xadd + sadd only if not in set, with MAXLEN and TTL
RE_ENQUEUE_LUA = """
local in_set = redis.call('SISMEMBER', KEYS[2], ARGV[1])
if in_set == 1 then
    return 0
else
    redis.call('XADD', KEYS[1], 'MAXLEN', '~', ARGV[4], '*', 'tx_id', ARGV[1], 'correlation_id', ARGV[2], 'payload', ARGV[3])
    redis.call('SADD', KEYS[2], ARGV[1])
    redis.call('EXPIRE', KEYS[2], ARGV[5])
    return 1
end
"""

async def reclaim_queued(db: AsyncSession, processing_ttl_seconds: int = 60):
    """
    Re-enqueue transactions that were not properly queued or are stuck in processing.
    - Finds transactions with status 'processing' and processing_started_at older than processing_ttl_seconds
      and re-enqueues them.
    - Finds transactions with status 'queued' but not present in the redis dedup set and re-enqueues.
    """
    try:
        now = datetime.utcnow()
        stuck_threshold = now - timedelta(seconds=processing_ttl_seconds)
        # 1) Stuck processing transactions
        q = select(Transaction).where(Transaction.status == "processing", Transaction.processing_started_at < stuck_threshold)
        res = await db.execute(q)
        stuck = res.scalars().all()
        for tx in stuck:
            try:
                payload = json.dumps(tx.payload if tx.payload is not None else {}, default=str)
                correlation_id = tx.correlation_id or ""
                await REDIS.eval(RE_ENQUEUE_LUA, 2, STREAM_KEY, INSTREAM_SET, tx.tx_id, correlation_id, payload, str(MAXLEN), str(TTL_SECONDS))
                logger.info("Re-enqueued stuck processing transaction", extra={"tx_id": tx.tx_id})
                # Optionally mark processing_started_at reset so it won't be re-picked immediately
                stmt = update(Transaction).where(Transaction.tx_id == tx.tx_id).values(processing_started_at=None, updated_at=datetime.utcnow())
                await db.execute(stmt)
                await db.commit()
            except Exception as e:
                logger.exception("Failed to re-enqueue stuck transaction", extra={"tx_id": tx.tx_id, "err": str(e)})
        # 2) Queued in DB but missing from redis dedup set
        q2 = select(Transaction).where(Transaction.status == "queued")
        res2 = await db.execute(q2)
        queued = res2.scalars().all()
        for tx in queued:
            try:
                existed = await REDIS.sismember(INSTREAM_SET, tx.tx_id)
                if not existed:
                    payload = json.dumps(tx.payload if tx.payload is not None else {}, default=str)
                    correlation_id = tx.correlation_id or ""
                    await REDIS.eval(RE_ENQUEUE_LUA, 2, STREAM_KEY, INSTREAM_SET, tx.tx_id, correlation_id, payload, str(MAXLEN), str(TTL_SECONDS))
                    logger.info("Re-enqueued queued transaction missing from redis set", extra={"tx_id": tx.tx_id})
            except Exception as e:
                logger.exception("Failed to re-enqueue queued transaction", extra={"tx_id": tx.tx_id, "err": str(e)})
    except Exception as e:
        logger.exception("Reclaim error", extra={"err": str(e)})
