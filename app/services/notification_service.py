import aiohttp
import hashlib
import redis.asyncio as redis
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from app.crud.notification import create_notification, update_notification_status, mark_notification_failed
from app.schemas.notification import NotificationCreate, AlertContext
from app.utils.logger import logger
from app.core.config import settings

MAX_ATTEMPTS = getattr(settings, "NOTIF_MAX_ATTEMPTS", 5)
RETRY_DELAY_SECONDS = getattr(settings, "NOTIF_RETRY_DELAY", 60)


class NotificationService:
    """Сервис уведомлений для fraud detection системы"""
    
    def __init__(self):
        self.redis_client = None
    
    async def _get_redis(self):
        """Получить Redis клиент для дедупликации"""
        if not self.redis_client:
            self.redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        return self.redis_client
    
    async def _generate_dedup_key(self, tx_id: str, channel: str, target: str) -> str:
        """Генерировать ключ дедупликации"""
        content = f"{tx_id}:{channel}:{target}"
        return f"notif_dedup:{hashlib.sha256(content.encode()).hexdigest()[:16]}"
    
    async def _is_duplicate(self, dedup_key: str) -> bool:
        """Проверить, отправлялось ли уведомление"""
        redis_client = await self._get_redis()
        return await redis_client.exists(dedup_key)
    
    async def _mark_sent(self, dedup_key: str):
        """Отметить уведомление как отправленное (TTL 24 часа)"""
        redis_client = await self._get_redis()
        await redis_client.setex(dedup_key, 86400, "sent")
    
    def _route_by_criticality(self, criticality: str) -> Dict[str, str]:
        """Определить маршрутизацию по уровню критичности"""
        routing = {
            "low": {"channels": ["webhook"], "priority": 1},
            "medium": {"channels": ["webhook", "telegram"], "priority": 2}, 
            "high": {"channels": ["webhook", "telegram"], "priority": 3},
            "critical": {"channels": ["webhook", "telegram"], "priority": 4}
        }
        return routing.get(criticality, routing["medium"])
    
    async def create_fraud_alert(
        self, 
        db, 
        alert_context: AlertContext,
        webhook_url: Optional[str] = None,
        telegram_chat_ids: Optional[List[str]] = None
    ) -> List[int]:
        """
        Создать алерт о мошеннической транзакции
        
        Args:
            db: AsyncSession
            alert_context: AlertContext с данными транзакции
            webhook_url: URL для webhook уведомлений
            telegram_chat_ids: список chat_id для Telegram
            
        Returns:
            List[int]: список ID созданных уведомлений
        """
        routing = self._route_by_criticality(alert_context.criticality_level)
        channels = routing["channels"]
        created_notifications = []
        
        # Формируем сообщение
        message = self._format_alert_message(alert_context)
        webhook_payload = self._format_webhook_payload(alert_context)
        
        # Webhook уведомления
        if "webhook" in channels and webhook_url:
            dedup_key = await self._generate_dedup_key(alert_context.tx_id, "webhook", webhook_url)
            if not await self._is_duplicate(dedup_key):
                notif = NotificationCreate(
                    tx_id=alert_context.tx_id,
                    channel="webhook",
                    target=webhook_url,
                    payload=webhook_payload
                )
                notification = await create_notification(db, notif)
                created_notifications.append(notification.id)
                logger.info(f"Created webhook notification {notification.id} for tx {alert_context.tx_id}")
        
        # Telegram уведомления  
        if "telegram" in channels and telegram_chat_ids:
            for chat_id in telegram_chat_ids:
                dedup_key = await self._generate_dedup_key(alert_context.tx_id, "telegram", chat_id)
                if not await self._is_duplicate(dedup_key):
                    notif = NotificationCreate(
                        tx_id=alert_context.tx_id,
                        channel="telegram",
                        target=chat_id,
                        payload={"message": message}
                    )
                    notification = await create_notification(db, notif)
                    created_notifications.append(notification.id)
                    logger.info(f"Created telegram notification {notification.id} for tx {alert_context.tx_id}")
        
        return created_notifications
    
    def _format_alert_message(self, alert_context: AlertContext) -> str:
        """Форматировать сообщение для Telegram"""
        rules_text = ", ".join(alert_context.triggered_rules) if alert_context.triggered_rules else "N/A"
        ml_text = f"{alert_context.ml_probability:.2%}" if alert_context.ml_probability else "N/A"
        
        return f"""🚨 FRAUD ALERT 🚨

🆔 Transaction: {alert_context.tx_id}
💰 Account: {alert_context.account}
💵 Amount: ${alert_context.amount:,.2f}
⏰ Time: {alert_context.timestamp.strftime('%Y-%m-%d %H:%M:%S')}
🚩 Level: {alert_context.criticality_level.upper()}

📋 Triggered Rules: {rules_text}
🤖 ML Probability: {ml_text}

🔗 Details: {alert_context.transaction_url}
"""
    
    def _format_webhook_payload(self, alert_context: AlertContext) -> Dict:
        """Форматировать payload для webhook"""
        return {
            "alert_type": "fraud_detection",
            "transaction": {
                "id": alert_context.tx_id,
                "account": alert_context.account,
                "amount": alert_context.amount,
                "timestamp": alert_context.timestamp.isoformat(),
                "url": alert_context.transaction_url
            },
            "detection": {
                "triggered_rules": alert_context.triggered_rules,
                "ml_probability": alert_context.ml_probability,
                "criticality_level": alert_context.criticality_level
            },
            "metadata": {
                "created_at": datetime.utcnow().isoformat(),
                "service": "fraud_detection_system"
            }
        }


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
                async with session.post(
                    target, 
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status >= 400:
                        text = await resp.text()
                        raise ValueError(f"Webhook returned status {resp.status}: {text}")
                        
        elif channel == "telegram":
            if not settings.TELEGRAM_BOT_TOKEN:
                raise ValueError("Telegram bot token not configured")
            
            url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
            telegram_payload = {
                "chat_id": target,
                "text": str(payload.get('message', 'Alert')),
                "parse_mode": "HTML"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url, 
                    json=telegram_payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status >= 400:
                        text = await resp.text()
                        raise ValueError(f"Telegram returned status {resp.status}: {text}")
        else:
            raise ValueError(f"Unsupported notification channel: {channel}")

        # Вычисляем латентность в миллисекундах
        latency = int((datetime.utcnow() - start).total_seconds() * 1000)
        
        # Помечаем как отправленное и устанавливаем дедупликацию
        await update_notification_status(
            db, 
            notif_id, 
            "sent", 
            sent_at=datetime.utcnow(), 
            delivery_latency_ms=latency
        )
        
        # Отмечаем в Redis для дедупликации
        service = NotificationService()
        dedup_key = await service._generate_dedup_key(tx_id, channel, target)
        await service._mark_sent(dedup_key)
        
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