from sqlalchemy import Column, String, JSON, DateTime, Text
from sqlalchemy.sql import func
from ..core.database import Base

class Transaction(Base):
    __tablename__ = "transactions_table_for_fraud_detection"

    id = Column(String, primary_key=True)
    correlation_id = Column(String, unique=True, index=True)
    payload = Column(JSON)
    status = Column(String, default="queued")  # queued, processing, done, alerted, failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    processing_started_at = Column(DateTime(timezone=True))
    processed_at = Column(DateTime(timezone=True))
    result = Column(JSON)