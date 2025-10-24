import aiohttp
from datetime import datetime
from app.crud.notification import create_notification, update_notification_status, mark_notification_failed
from app.utils.logger import logger
from app.core.config import settings

MAX_ATTEMPTS = getattr(settings, "NOTIF_MAX_ATTEMPTS", 5)

async def send_notification(notif: dict, db):
    """
    Отправляет уведомление через соответствующий канал
    
    Args:
        notif (dict): Уведомление из БД с полями:
            - id: ID уведомления
            - tx_id: ID транзакции
            - channel: канал отправки (webhook/telegram)
            - target: URL для webhook или chat_id для telegram
            - payload: данные для отправки
            - attempts: количество попыток
        db (AsyncSession): сессия БД
    """
    start = datetime.utcnow()
    notif_id = notif.get('id')
    tx_id = notif.get('tx_id')
    channel = notif.get('channel')
    target = notif.get('target')
    payload = notif.get('payload', {})

    logger.info(
        "Sending notification", 
        extra={
            "notif_id": notif_id,
            "tx_id": tx_id,
            "channel": channel
        }
    )

    try:
        if channel == "webhook":
            if not target:
                raise ValueError("No webhook URL configured")
            async with aiohttp.ClientSession() as session:
                async with session.post(target, json=payload) as resp:
                    if resp.status >= 400:
                        text = await resp.text()
                        raise ValueError(f"Webhook returned status {resp.status}: {text}")
                    
        elif channel == "telegram":
            if not settings.TELEGRAM_BOT_TOKEN:
                raise ValueError("Telegram bot token not configured")
            
            url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
            telegram_payload = {
                "chat_id": target,
                "text": str(payload.get('message', 'Alert'))  # ensure text is string
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=telegram_payload) as resp:
                    if resp.status >= 400:
                        text = await resp.text()
                        raise ValueError(f"Telegram returned status {resp.status}: {text}")
        else:
            raise ValueError(f"Unsupported notification channel: {channel}")

        # Вычисляем латентность в миллисекундах
        latency = int((datetime.utcnow() - start).total_seconds() * 1000)
        
        # Помечаем как отправленное
        await update_notification_status(
            db, 
            notif_id, 
            "sent", 
            sent_at=datetime.utcnow(), 
            delivery_latency_ms=latency
        )
        
        logger.info(
            "Notification sent successfully", 
            extra={
                "notif_id": notif_id,
                "tx_id": tx_id,
                "channel": channel,
                "latency_ms": latency
            }
        )
            
    except Exception as e:
        attempts = (notif.get("attempts") or 0) + 1
        await mark_notification_failed(db, notif_id, str(e), attempts)
        
        logger.error(
            "Notification failed", 
            extra={
                "notif_id": notif_id,
                "tx_id": tx_id,
                "channel": channel,
                "error": str(e),
                "attempts": attempts
            }
        )