from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from datetime import datetime

class AlertContext(BaseModel):
    """Контекст алерта для уведомлений"""
    tx_id: str
    account: str
    amount: float
    timestamp: datetime
    triggered_rules: List[str]
    ml_probability: Optional[float] = None
    transaction_url: str
    criticality_level: str  # low, medium, high, critical
    
class NotificationCreate(BaseModel):
    tx_id: str
    channel: str  # webhook, telegram, etc
    target: str  # URL для webhook, chat_id для telegram
    payload: Dict[Any, Any]  # JSON данные для отправки
    attempts: Optional[int] = 0