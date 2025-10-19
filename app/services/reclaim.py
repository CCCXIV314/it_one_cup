import asyncio
import json
from typing import List
from datetime import datetime
import redis.asyncio as redis
from app.core.config import settings
from app.crud.transaction import get_transactions
from app.utils.logger import logger

REDIS = redis.from_url(settings.REDIS_URL, decode_responses=True)
STREAM_KEY = getattr(settings, "STREAM_KEY", "transactions:stream")
INSTREAM_SET = "transactions:in_stream"
MAXLEN = 10000

async def reclaim_queued(db):
    """
    Проверяет транзакции со статусом 'queued' в БД и пытается (ре)поставить их в Redis stream,
    если они отсутствуют (используется Redis SET INSTREAM_SET для дешёвой проверки).
    Это упрощённый, но практичный reclaim: работает совместно с ingestion -> worker, которые манипулируют INSTREAM_SET.
    """
    try:
        queued = await get_transactions(db, skip=0, limit=1000, status="queued")
        if not queued:
            return
        for tx in queued:
            tx_id = str(tx.id)
            try:
                existed = await REDIS.sismember(INSTREAM_SET, tx_id)
                if not existed:
                    # push to stream and add to set atomically using pipeline
                    payload = json.dumps(tx.payload if hasattr(tx, "payload") else {})
                    pipe = REDIS.pipeline()
                    pipe.xadd(STREAM_KEY, {"tx_id": tx_id, "correlation_id": getattr(tx, "correlation_id", ""), "payload": payload}, maxlen=MAXLEN, approximate=True)
                    pipe.sadd(INSTREAM_SET, tx_id)
                    await pipe.execute()
                    logger.info("Re-enqueued transaction to stream", extra={"tx_id": tx_id})
            except Exception as e:
                logger.exception("Failed to re-enqueue transaction", extra={"tx_id": tx_id, "err": str(e)})
    except Exception as e:
        logger.exception("Reclaim error", extra={"err": str(e)})
