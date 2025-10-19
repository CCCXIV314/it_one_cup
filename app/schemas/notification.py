from pydantic import BaseModel
from typing import Optional

class NotificationCreate(BaseModel):
    tx_id: str
    provider: str
    message: str