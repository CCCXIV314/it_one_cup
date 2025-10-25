# app/workers/transaction_worker.py
import asyncio
import os
import json
import time
import logging
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.services.rules_engine import RulesEngine  # assumes async apply method
from app.crud.transaction import upsert_transaction_result, create_transaction, update_status
from app.crud.notification import create_notification
from prometheus_client import Counter, Histogram
from app.utils.logger import logger

# logger = logging.getLogger("fraud_service")

REDIS_URL = settings.REDIS_URL
STREAM_KEY = settings.STREAM_KEY
GROUP = settings.STREAM_GROUP
CONSUMER_NAME = f"{settings.STREAM_CONSUMER_PREFIX}-{os.getpid()}"
BATCH_COUNT = settings.STREAM_BATCH
IDLE_TIMEOUT_MS = settings.STREAM_IDLE_TIMEOUT_MS

proc_counter = Counter("transactions_processed_total", "Total processed transactions")
alert_counter = Counter("transactions_alerted_total", "Total alerted transactions")
processing_hist = Histogram("transaction_processing_seconds", "Time to process transaction")

class StreamWorker:
    def __init__(self, rules_engine: RulesEngine):
        self.redis = Redis.from_url(REDIS_URL, decode_responses=True)
        self.rules = rules_engine
        self.semaphore = asyncio.Semaphore(settings.WORKER_CONCURRENCY)
        self._reclaim_task = None

    async def ensure_group(self):
        try:
            await self.redis.xgroup_create(STREAM_KEY, GROUP, id="$", mkstream=True)
        except Exception:
            # if group exists, ignore
            pass

    async def start(self):
        await self.ensure_group()
        self._reclaim_task = asyncio.create_task(self._reclaim_loop())
        await self._consume_loop()

    async def _consume_loop(self):
        while True:
            try:
                resp = await self.redis.xreadgroup(GROUP, CONSUMER_NAME, {STREAM_KEY: ">"}, count=BATCH_COUNT, block=5000)
                if not resp:
                    await asyncio.sleep(0.1)
                    continue
                for stream_key, messages in resp:
                    for msg_id, fields in messages:
                        # decode fields (redis returns dict[str,str] because decode_responses=True)
                        payload_raw = fields.get("payload") or fields.get("data") or "{}"
                        try:
                            tx = json.loads(payload_raw)
                        except Exception:
                            logger.exception("Invalid JSON payload, ack to drop: %s", payload_raw)
                            # ack to drop bad message
                            await self.redis.xack(STREAM_KEY, GROUP, msg_id)
                            continue

                        await self.semaphore.acquire()
                        asyncio.create_task(self._handle_message(msg_id, tx))
            except Exception as e:
                logger.exception("Consume loop error: %s", e)
                await asyncio.sleep(1)

    async def _handle_message(self, msg_id: str, tx: dict):
        try:
            start = time.time()
            async with AsyncSessionLocal() as session:  # new session per message
                try:
                    # ensure transaction exists (idempotency)
                    # Используем id из транзакции
                    tx_id = tx.get("id")
                    correlation_id = tx.get("correlation_id")
                    
                    if not tx_id or not correlation_id:
                        logger.error("Missing required fields", 
                                   extra={"tx_id": tx_id, "correlation_id": correlation_id})
                        raise ValueError("Missing required fields: id or correlation_id")
                except Exception as e:
                    logger.error("Error ensuring transaction exists", 
                               extra={"error": str(e), "tx_id": tx.get('id'), "correlation_id": tx.get('correlation_id')})
                    # ignore creation error; continue processing existing
                    pass

                # Apply rules
                # Перед обработкой помечаем транзакцию как processing
                try:
                    await update_status(session, tx_id, "processing")
                except Exception as e:
                    logger.warning("Failed to mark processing", extra={"tx_id": tx_id, "error": str(e)})

                # Применяем правила
                result = await self.rules.apply(tx, session=session)
                # Persist
                await upsert_transaction_result(session, tx, result)

                if result.get("alert"):
                    # Создаем уведомление для алерта
                    try:
                        from app.schemas.notification import NotificationCreate
                        
                        alert_message = (
                            f"⚠️ Подозрительная транзакция!\n\n"
                            f"ID: {tx_id}\n"
                            f"От: {tx.get('sender_account')}\n"
                            f"Кому: {tx.get('receiver_account')}\n"
                            f"Сумма: {tx.get('amount')}\n"
                            f"Тип: {tx.get('transaction_type')}\n"
                            f"\nПричины:\n" + 
                            "\n".join([f"- {a.get('reason')}" for a in result.get('alerts', [])])
                        )
                        
                        notif_schema = NotificationCreate(
                            tx_id=tx_id,
                            channel="telegram",  # Используем Telegram
                            target="5151626760",  # ID чата из not_bot.py
                            payload={
                                "message": alert_message,
                                "tx_id": tx_id,
                                "correlation_id": correlation_id,
                                "transaction": tx,
                                "result": result
                            }
                        )
                        await create_notification(session, notif_schema)
                        logger.info(
                            "Created notification", 
                            extra={
                                "tx_id": tx_id, 
                                "correlation_id": correlation_id,
                                "channel": "telegram"
                            }
                        )
                    except Exception as e:
                        logger.error(
                            "Failed to create notification", 
                            extra={
                                "tx_id": tx.get('id'),
                                "correlation_id": tx.get('correlation_id'),
                                "error": str(e)
                            }
                        )

                proc_counter.inc()
                if result.get("alert"):
                    alert_counter.inc()
                processing_hist.observe(time.time() - start)

                # Подтверждаем обработку сообщения
                await self.redis.xack(STREAM_KEY, GROUP, msg_id)

                # Удаляем из множества дедупликации входящих транзакций
                try:
                    await self.redis.srem("transactions:in_stream", tx_id)
                except Exception as e:
                    logger.warning(
                        "Failed to remove from dedup set",
                        extra={
                            "tx_id": tx.get('id'),
                            "correlation_id": tx.get('correlation_id'),
                            "error": str(e)
                        }
                    )
        except Exception as e:
            # Не подтверждаем, чтобы сообщение осталось pending и было перехвачено reclaim-циклом
            logger.exception("Processing failed for %s: %s", msg_id, str(e))
        finally:
            self.semaphore.release()

    async def _reclaim_loop(self):
        while True:
            try:
                pending = await self.redis.xpending_range(
                    STREAM_KEY,
                    GROUP,
                    min="-",
                    max="+",
                    count=100
                )
                if not pending:
                    await asyncio.sleep(10)
                    continue

                for entry in pending:
                    # redis-py can return dicts, tuples or objects depending on version
                    _msg_id = None
                    idle_ms = None
                    try:
                        if isinstance(entry, dict):
                            _msg_id = entry.get("message_id") or entry.get("id") or entry.get("msg_id")
                            idle_ms = (
                                entry.get("idle")
                                or entry.get("time_since_delivered")
                                or entry.get("idle_time")
                            )
                        elif isinstance(entry, (list, tuple)) and len(entry) >= 4:
                            # (message_id, consumer, idle, delivered)
                            _msg_id = entry[0]
                            idle_ms = entry[2]
                        else:
                            # Named tuple / object style
                            _msg_id = getattr(entry, "message_id", None) or getattr(entry, "id", None)
                            idle_ms = getattr(entry, "idle", None) or getattr(entry, "time_since_delivered", None)
                    except Exception:
                        _msg_id, idle_ms = None, None

                    if _msg_id is None or idle_ms is None:
                        # skip unknown entry shape
                        continue
                    msg_id = _msg_id
                    if idle_ms > IDLE_TIMEOUT_MS:
                        try:
                            claimed = await self.redis.xclaim(
                                STREAM_KEY,
                                GROUP,
                                CONSUMER_NAME,
                                min_idle_time=IDLE_TIMEOUT_MS,
                                message_ids=[msg_id]
                            )
                            for mid, data in claimed:
                                payload_raw = data.get("payload") or data.get("data") or "{}"
                                try:
                                    tx = json.loads(payload_raw)
                                except Exception:
                                    await self.redis.xack(STREAM_KEY, GROUP, mid)
                                    continue
                                await self.semaphore.acquire()
                                asyncio.create_task(self._handle_message(mid, tx))
                        except Exception as e:
                            logger.exception("xclaim failed: %s", e)
            except Exception as e:
                logger.exception("Reclaim loop error: %s", e)

            await asyncio.sleep(10)

# helper to start worker (used in main.py)
async def start_transaction_worker(rules_engine):
    worker = StreamWorker(rules_engine=rules_engine)
    await worker.start()