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

async def _send_telegram(target: str, payload: dict):
    """
    Отправка сообщения в Telegram через Bot API.
    target: chat_id
    payload: ожидается dict с ключом "message" (текст); если нет, сериализуем целиком.
    """
    if not TELEGRAM_API:
        raise RuntimeError("TELEGRAM_BOT_TOKEN not configured")

    text = None
    if isinstance(payload, dict):
        text = payload.get("message")
    if not text:
        try:
            text = json.dumps(payload, ensure_ascii=False)
        except Exception:
            text = str(payload)

    data = {
        "chat_id": target,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    async with aiohttp.ClientSession() as sess:
        async with sess.post(TELEGRAM_API, json=data, timeout=15) as resp:
            body = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(f"Telegram API error {resp.status}: {body}")
            try:
                res = await resp.json()
                if not res.get("ok", False):
                    raise RuntimeError(f"Telegram API not ok: {res}")
            except Exception:
                # Если не JSON — считаем успехом при 2xx
                pass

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
            await _send_telegram(str(notif.target), notif.payload)
        elif notif.channel == "webhook":
            await _send_webhook(str(notif.target), notif.payload)
        else:
            raise ValueError(f"Unknown notification channel: {notif.channel}")

        # Помечаем как успешно отправленное
        duration = time.time() - start
        await mark_notification_sent(session, notif.id, delivery_latency_ms=int(duration * 1000))

        # Обновляем метрики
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
        # Для известных необратимых ошибок Telegram (403 Forbidden: bot was blocked by the user)
        # не делаем повторных попыток и сразу помечаем как failed
        err_str = str(e) if e else ""
        if "403" in err_str or "Forbidden" in err_str:
            attempts = 5  # достигнем порога, чтобы пометить failed без ретраев
        else:
            attempts += 1
        logger.error(
            "Failed to process notification",
            extra={
                "notif_id": notif.id,
                "tx_id": notif.tx_id,
                "channel": getattr(notif, 'channel', 'unknown'),
                "error": err_str,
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
                for r in rows:
                    # Обрабатываем последовательно, чтобы избежать гонок в одной сессии
                    await process_one_notification(session, r)
        except Exception as e:
            logger.exception("Notification loop error: %s", e)
        await asyncio.sleep(poll_interval)

async def start_notification_worker():
    await notification_loop()