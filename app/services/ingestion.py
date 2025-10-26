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
REDIS_TTL_SECONDS = getattr(settings, "REDIS_TTL_SECONDS", 259200)  # 3 дня
REDIS = redis.from_url(getattr(settings, "REDIS_URL", "redis://localhost:6379"), decode_responses=True)

async def ingest_transaction(tx: TransactionCreate, db: AsyncSession):
    """
    Асинхронный приём транзакции:
    - генерация correlation_id для трассировки
    - сохранение в БД с проверкой дубликатов
    - отправка в Redis Stream
    
    Возвращает dict с id транзакции, correlation_id и статусом.
    """
    # Генерируем correlation_id для трассировки
    tx.correlation_id = str(uuid.uuid4())
    logger.info("Processing transaction", extra={"correlation_id": tx.correlation_id, "tx_id": tx.id})

    # Проверяем существование транзакции
    existing = await get_transaction(db, tx.id)
    if existing:
        logger.info("Found existing transaction", extra={
            "tx_id": tx.id, 
            "correlation_id": existing.correlation_id,
            "status": existing.status
        })
        # Если Redis был перезапущен и стрим пуст, повторно поставим в очередь
        # только когда статус ещё не финальный
        if str(existing.status).lower() in ("queued", "processing"):
            try:
                corr = existing.correlation_id or tx.correlation_id
                payload_json = tx.model_dump_json()
                lua = """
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
                res = await REDIS.eval(lua, 2, REDIS_STREAM_KEY, REDIS_INSTREAM_SET, tx.id, corr, payload_json, str(REDIS_MAXLEN), str(REDIS_TTL_SECONDS))
                if res == 1:
                    logger.info("Re-queued existing transaction to redis stream", extra={
                        "tx_id": tx.id,
                        "correlation_id": corr
                    })
            except Exception as e:
                logger.warning("Failed to re-queue existing transaction", extra={
                    "tx_id": tx.id,
                    "correlation_id": existing.correlation_id,
                    "error": str(e)
                })

        return {
            "id": tx.id,
            "correlation_id": existing.correlation_id,
            "status": existing.status,
            "result": existing.result if hasattr(existing, 'result') else None
        }
        
    # Создаём новую транзакцию
    try:
        new_tx = await create_transaction(db, tx, tx.correlation_id)
        if not new_tx:
            logger.error("Failed to create transaction", extra={
                "tx_id": tx.id, 
                "correlation_id": tx.correlation_id
            })
            raise HTTPException(status_code=500, detail="Failed to create transaction")
    except Exception as e:
        logger.exception("DB insert failed", extra={
            "tx_id": tx.id, 
            "correlation_id": tx.correlation_id,
            "error": str(e)
        })
        raise HTTPException(status_code=500, detail="DB error creating transaction")

    # Готовим данные для Redis
    # JSON строка с корректной сериализацией datetime/enum
    payload = tx.model_dump_json()

    # Lua script для атомарной операции: проверка в set + добавление в stream с MAXLEN и TTL
    lua = """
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

    try:
        res = await REDIS.eval(lua, 2, REDIS_STREAM_KEY, REDIS_INSTREAM_SET, 
                             tx.id, tx.correlation_id, payload, str(REDIS_MAXLEN), str(REDIS_TTL_SECONDS))
        if res == 1:
            logger.info("Transaction queued to redis stream", extra={
                "tx_id": tx.id,
                "correlation_id": tx.correlation_id
            })
        else:
            logger.info("Transaction already in stream", extra={
                "tx_id": tx.id,
                "correlation_id": tx.correlation_id
            })
    except Exception as e:
        logger.exception("Redis error", extra={
            "tx_id": tx.id,
            "correlation_id": tx.correlation_id,
            "error": str(e)
        })
        raise HTTPException(status_code=503, detail="Temporary error queuing transaction")

    return {
        "id": tx.id,
        "correlation_id": tx.correlation_id,
        "status": "queued"
    }


async def ensure_stream_ttl():
    """
    Устанавливает TTL для Redis stream, если он еще не установлен.
    Вызывается периодически для обеспечения автоматического удаления старых данных.
    """
    try:
        # Проверяем, есть ли TTL на stream
        ttl = await REDIS.ttl(REDIS_STREAM_KEY)
        if ttl == -1:  # TTL не установлен
            await REDIS.expire(REDIS_STREAM_KEY, REDIS_TTL_SECONDS)
            logger.info("Set TTL for Redis stream", extra={
                "stream_key": REDIS_STREAM_KEY,
                "ttl_seconds": REDIS_TTL_SECONDS,
                "ttl_days": REDIS_TTL_SECONDS // 86400
            })
        elif ttl < 86400:  # Меньше 1 дня - продлеваем
            await REDIS.expire(REDIS_STREAM_KEY, REDIS_TTL_SECONDS)
            logger.info("Extended TTL for Redis stream", extra={
                "stream_key": REDIS_STREAM_KEY,
                "ttl_seconds": REDIS_TTL_SECONDS
            })
    except Exception as e:
        logger.warning("Failed to set stream TTL", extra={"error": str(e)})