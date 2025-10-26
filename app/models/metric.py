from sqlalchemy import Column, Integer, String, Float, JSON, DateTime, func, Sequence
from ..core.database import Base

class Metric(Base):
    __tablename__ = "metrics"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    metric_name = Column(String)
    metric_value = Column(Float)
    meta = Column(JSON)
    ts = Column(DateTime(timezone=True), server_default=func.now())