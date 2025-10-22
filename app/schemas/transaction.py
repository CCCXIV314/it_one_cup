from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, Dict, Any, ClassVar
from datetime import datetime, timezone
from enum import Enum
import re


class TransactionType(str, Enum):
    transfer = "transfer"
    payment = "payment"
    withdrawal = "withdrawal"
    deposit = "deposit"

ACCOUNT_REGEX = r"^ACC\d{6}$"
class TransactionCreate(BaseModel):
    id: str = Field(..., description="Unique transaction ID")
    correlation_id: str = Field(..., description="Unique transaction ID in service")
    amount: float = Field(..., gt=0, description="Amount must be > 0")
    from_account: str = Field(..., pattern=ACCOUNT_REGEX, description="Sender account ID e.g. ACC123456")
    to_account: str = Field(..., pattern=ACCOUNT_REGEX, description="Receiver account ID e.g. ACC654321")
    timestamp: datetime = Field(..., description="ISO datetime, must not be in the future")
    type: TransactionType

    # Optional: additional fields from your dataset ( examples )
    merchant_category: Optional[str] = None
    location: Optional[str] = None
    device_used: Optional[str] = None
    ip_address: Optional[str] = None
    device_hash: Optional[str] = None

    @field_validator("from_account", "to_account")
    def check_account_format(cls, v):
        # ensure uppercase and match pattern
        if not re.match(ACCOUNT_REGEX, v):
            raise ValueError(f"account id '{v}' does not match required format (e.g. ACC123456)")
        return v

    @field_validator("timestamp")
    def timestamp_not_in_future(cls, v: datetime):
        # Normalize to timezone-aware UTC for comparison
        now = datetime.now(timezone.utc)
        if v.tzinfo is None:
            # treat naive datetimes as UTC (or change policy if you prefer local tz)
            v_aware = v.replace(tzinfo=timezone.utc)
        else:
            v_aware = v.astimezone(timezone.utc)

        if v_aware > now:
            raise ValueError("timestamp cannot be in the future")
        return v_aware

    @model_validator(mode='after')
    def sanity_checks(self):
        # Example additional sanity check: from_account and to_account should not be identical
        if self.from_account == self.to_account:
            raise ValueError("from_account and to_account must differ")
        return self

    class Config:
        use_enum_values = True
        schema_extra = {
            "example": {
                "id": "T123",
                "amount": 1000.0,
                "from_account": "ACC650967",
                "to_account": "ACC418106",
                "timestamp": "2023-03-30T02:15:25.048740Z",
                "type": "payment",
                "merchant_category": "travel",
                "location": "Tokyo",
                "device_used": "atm",
                "ip_address": "119.244.21.32",
                "device_hash": "D1585358",
            }
        }

class TransactionResponse(BaseModel):
    id: str
    status: str
    result: Optional[Dict[str, Any]] = None