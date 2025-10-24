from pydantic import BaseModel
from typing import Optional, Dict, Any

class NotificationCreate(BaseModel):
    tx_id: str
    channel: str  # webhook, telegram, etc
    target: str  # URL для webhook, chat_id для telegram
    payload: Dict[Any, Any]  # JSON данные для отправки
    attempts: Optional[int] = 0