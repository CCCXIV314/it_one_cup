# app/workers/notification_worker.py
import asyncio
import os
import json
import time
import logging
import aiohttp
from redis.asyncio import Redis
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.crud.notification import fetch_pending_notifications, mark_notification_sent, mark_notification_failed
from prometheus_client import Counter, Histogram
from app.utils.logger import logger

# logger = logging.getLogger("notification_worker")

REDIS_URL = settings.REDIS_URL
STREAM_KEY = "notifications:stream"
GROUP = "notifications_group"
CONSUMER_NAME = f"notif-{os.getpid()}"

notif_sent = Counter("notifications_sent_total", "Notifications sent successfully")
notif_failed = Counter("notifications_failed_total", "Notifications failed")
notif_latency = Histogram("notification_latency_seconds", "Time for sending notifications")

TELEGRAM_BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN
TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage" if TELEGRAM_BOT_TOKEN else None
NOTIF_MAX_RETRIES = 5
BACKOFF_BASE = 2.0

async def _send_telegram(target: str, message: str):
    if not TELEGRAM_API:
        raise RuntimeError("Telegram not configured")
    async with aiohttp.ClientSession() as sess:
        resp = await sess.post(TELEGRAM_API, json={"chat_id": target, "text": message}, timeout=10)
        text = await resp.text()
        if resp.status >= 400:
            raise RuntimeError(f"Telegram error {resp.status}: {text}")
        return text

async def _send_webhook(target: str, payload: dict):
    async with aiohttp.ClientSession() as sess:
        resp = await sess.post(target, json=payload, timeout=10)
        text = await resp.text()
        if resp.status >= 400:
            raise RuntimeError(f"Webhook error {resp.status}: {text}")
        return text

async def process_one_notification(session, notif):
    """
    Обрабатывает одно уведомление:
    - отправляет через соответствующий канал
    - обновляет статус в БД
    - обновляет метрики
    
    Args:
        session: SQLAlchemy session
        notif: ORM модель уведомления
    """
    attempts = notif.attempts or 0
    start = time.time()
    
    try:
        # Валидируем обязательные поля
        if not notif.channel or not notif.target:
            raise ValueError(f"Missing required fields: channel={notif.channel}, target={notif.target}")

        # Отправляем уведомление через соответствующий сервис
        if notif.channel == "telegram":
            await _send_telegram(str(notif.target), notif.payload.get("message", "Alert"))
        elif notif.channel == "webhook":
            await _send_webhook(str(notif.target), notif.payload)
        else:
            raise ValueError(f"Unknown notification channel: {notif.channel}")

        # Помечаем как успешно отправленное
        await mark_notification_sent(session, notif.id)
        
        # Обновляем метрики
        duration = time.time() - start
        notif_sent.inc()
        notif_latency.observe(duration)
        
        logger.info(
            "Notification processed successfully",
            extra={
                "notif_id": notif.id,
                "tx_id": notif.tx_id,
                "channel": notif.channel,
                "duration": duration
            }
        )
        
    except Exception as e:
        attempts += 1
        logger.error(
            "Failed to process notification",
            extra={
                "notif_id": notif.id,
                "tx_id": notif.tx_id,
                "channel": getattr(notif, 'channel', 'unknown'),
                "error": str(e),
                "attempts": attempts
            }
        )
        
        await mark_notification_failed(session, notif.id, str(e), attempts)
        notif_failed.inc()

async def notification_loop(poll_interval: float = 1.0):
    redis = Redis.from_url(REDIS_URL, decode_responses=True)
    # ensure group
    try:
        await redis.xgroup_create(STREAM_KEY, GROUP, id="$", mkstream=True)
    except Exception:
        pass

    while True:
        try:
            async with AsyncSessionLocal() as session:
                rows = await fetch_pending_notifications(session, limit=20)
                tasks = []
                for r in rows:
                    tasks.append(asyncio.create_task(process_one_notification(session, r)))
                if tasks:
                    await asyncio.gather(*tasks)
        except Exception as e:
            logger.exception("Notification loop error: %s", e)
        await asyncio.sleep(poll_interval)

async def start_notification_worker():
    await notification_loop()