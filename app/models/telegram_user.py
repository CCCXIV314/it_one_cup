from sqlalchemy import Column, Integer, String, DateTime, Boolean, func
from ..core.database import Base

class TelegramUser(Base):
    __tablename__ = "telegram_users"

    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(String, unique=True, index=True, nullable=False)  # Telegram user ID
    username = Column(String, nullable=True)  # Telegram username (@username)
    first_name = Column(String, nullable=True)  # Telegram first name
    last_name = Column(String, nullable=True)  # Telegram last name
    is_active = Column(Boolean, default=True)  # Может получать уведомления
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), default=func.now())