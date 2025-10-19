import aiohttp
from datetime import datetime
from ..crud.notification import create_notification, update_notification_status
from ..utils.logger import logger

async def send_notification(notif: dict, db):
    start = datetime.utcnow()
    try:
        if notif['provider'] == "webhook":
            async with aiohttp.ClientSession() as session:
                async with session.post(settings.webhook_url, json=notif['message']):
                    pass
        elif notif['provider'] == "telegram":
            # Stub Telegram send
            url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json={"chat_id": notif['chat_id'], "text": notif['message']}):
                    pass
        
        latency = int((datetime.utcnow() - start).total_seconds() * 1000)
        update_notification_status(db, notif['id'], "sent", datetime.utcnow(), latency)
        logger.info("Notification sent", extra={"notif_id": notif['id']})
    except Exception as e:
        update_notification_status(db, notif['id'], "failed", last_error=str(e))
        logger.error("Notification failed", extra={"notif_id": notif['id'], "error": str(e)})
        # Retry logic: increment attempts, requeue if < max