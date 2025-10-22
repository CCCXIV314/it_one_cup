import aiohttp
from datetime import datetime
from app.crud.notification import create_notification, update_notification_status, mark_notification_failed
from app.utils.logger import logger
from app.core.config import settings

MAX_ATTEMPTS = getattr(settings, "NOTIF_MAX_ATTEMPTS", 5)

async def send_notification(notif: dict, db):
    """
    notif: dict-like object representing notification from DB, expected keys:
      - id, provider, message, attempts, chat_id (for telegram), etc.
    db: AsyncSession
    """
    start = datetime.utcnow()
    notif_id = notif.get('id')
    try:
        if notif.get('provider') == "webhook":
            url = notif.get('webhook_url') or getattr(settings, "webhook_url", None)
            if not url:
                raise ValueError("No webhook URL configured")
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=notif.get('message', {})) as resp:
                    if resp.status >= 400:
                        raise ValueError(f"Webhook returned status {resp.status}")
        elif notif.get('provider') == "telegram":
            # Telegram send
            url = f"https://api.telegram.org/bot{getattr(settings, 'telegram_bot_token', '')}/sendMessage"
            payload = {"chat_id": notif.get('chat_id'), "text": notif.get('message')}
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload) as resp:
                    if resp.status >= 400:
                        text = await resp.text()
                        raise ValueError(f"Telegram returned status {resp.status}: {text}")
        else:
            # other providers (email, sms) could be added
            raise ValueError("Unsupported provider")

        latency = int((datetime.utcnow() - start).total_seconds() * 1000)
        # mark sent
        await update_notification_status(db, notif_id, "sent", sent_at=datetime.utcnow(), delivery_latency_ms=latency)
        logger.info("Notification sent", extra={"notif_id": notif_id, "latency_ms": latency})
    except Exception as e:
        # Retry logic
        attempts = (notif.get("attempts") or 0) + 1
        await mark_notification_failed(db, notif_id, str(e), attempts)
        logger.error("Notification failed; scheduled retry if attempts left", extra={"notif_id": notif_id, "error": str(e), "attempts": attempts})