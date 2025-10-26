from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class TelegramUserBase(BaseModel):
    telegram_id: str
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_active: bool = True

class TelegramUserCreate(TelegramUserBase):
    pass

class TelegramUserUpdate(BaseModel):
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_active: Optional[bool] = None

class TelegramUser(TelegramUserBase):
    id: int
    created_at: datetime
    last_seen_at: Optional[datetime] = None

    class Config:
        from_attributes = True