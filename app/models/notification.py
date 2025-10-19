from sqlalchemy import Column, Integer, String, DateTime, Text, func
from ..core.database import Base

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    tx_id = Column(String)
    provider = Column(String)  # telegram, email, webhook
    status = Column(String)  # pending, sent, failed
    attempts = Column(Integer, default=0)
    last_error = Column(Text)
    next_try_at = Column(DateTime, default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    sent_at = Column(DateTime(timezone=True))
    delivery_latency_ms = Column(Integer)