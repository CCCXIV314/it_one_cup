from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime

class TransactionCreate(BaseModel):
    id: str = Field(..., description="Unique transaction ID")
    correlation_id: str = Field(..., description="Correlation ID for tracing")
    amount: float = Field(..., gt=0)
    from_account: str
    to_account: str
    timestamp: datetime
    type: str  # transfer, payment, etc.

    class Config:
        json_schema_extra = {
            "example": {
                "id": "tx123",
                "correlation_id": "corr123",
                "amount": 1000.0,
                "from_account": "acc1",
                "to_account": "acc2",
                "timestamp": "2025-10-19T10:00:00Z",
                "type": "transfer"
            }
        }

class TransactionResponse(BaseModel):
    id: str
    correlation_id: str
    status: str
    result: Optional[Dict[str, Any]] = None