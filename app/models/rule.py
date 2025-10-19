from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON, func
from ..core.database import Base

class Rule(Base):
    __tablename__ = "rules"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)  # threshold, pattern, composite, ml
    enabled = Column(Boolean, default=True)
    priority = Column(Integer, default=100)
    config = Column(JSON, nullable=False)
    version = Column(Integer, default=1)
    created_by = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class RuleHistory(Base):
    __tablename__ = "rules_history"

    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(Integer)
    action = Column(String, nullable=False)  # create, update, enable, disable, delete
    diff = Column(JSON)
    changed_by = Column(String)
    changed_at = Column(DateTime(timezone=True), server_default=func.now())