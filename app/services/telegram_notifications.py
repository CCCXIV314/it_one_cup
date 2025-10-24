from typing import Dict, Any
from app.crud.notification import create_notification
from app.models.notification import Notification
from app.schemas.notification import NotificationCreate
from sqlalchemy.ext.asyncio import AsyncSession

async def create_telegram_alert(
    db: AsyncSession,
    tx_id: str,
    chat_id: str,
    message: str,
    extra_data: Dict[Any, Any] = None
) -> Notification:
    """
    Создает уведомление для отправки в Telegram
    
    Args:
        db: AsyncSession - сессия БД
        tx_id: str - ID транзакции
        chat_id: str - ID чата Telegram
        message: str - текст сообщения
        extra_data: dict - дополнительные данные для отправки
    """
    payload = {
        "message": message,
        **(extra_data or {})
    }
    
    notif = NotificationCreate(
        tx_id=tx_id,
        channel="telegram",
        target=chat_id,
        payload=payload
    )
    
    return await create_notification(db, notif)