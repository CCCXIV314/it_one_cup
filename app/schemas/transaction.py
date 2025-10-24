from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict
from typing import Optional, Dict, Any, ClassVar, List
from datetime import datetime, timezone
from enum import Enum
import re
import uuid


class TransactionType(str, Enum):
    transfer = "transfer"
    payment = "payment"
    withdrawal = "withdrawal"
    deposit = "deposit"


ACCOUNT_REGEX = r"^ACC\d{6}$"


class IncomingTransaction(BaseModel):
    """Схема для входящего JSON-формата из внешних систем"""
    transaction_id: str
    timestamp: datetime
    sender_account: str
    receiver_account: str
    amount: float
    transaction_type: str
    merchant_category: Optional[str] = None
    location: Optional[str] = None
    device_used: Optional[str] = None
    time_since_last_transaction: Optional[float] = None
    spending_deviation_score: Optional[float] = None
    velocity_score: Optional[float] = None
    geo_anomaly_score: Optional[float] = None
    payment_channel: Optional[str] = None
    ip_address: Optional[str] = None
    device_hash: Optional[str] = None

    def to_internal(self) -> 'TransactionCreate':
        """
        Конвертация входящей транзакции во внутренний формат.
        correlation_id генерируется на уровне сервиса.
        """
        return TransactionCreate(
            id=self.transaction_id,  # используем исходный id транзакции
            amount=self.amount,
            from_account=self.sender_account,
            to_account=self.receiver_account,
            timestamp=self.timestamp,
            type=self.transaction_type,
            merchant_category=self.merchant_category,
            location=self.location,
            device_used=self.device_used,
            ip_address=self.ip_address,
            device_hash=self.device_hash
        )


class TransactionCreate(BaseModel):
    """Внутренняя схема транзакции для обработки в сервисе"""
    id: str = Field(..., description="ID транзакции, приходящий извне")
    correlation_id: Optional[str] = Field(None, description="Внутренний ID для трассировки, генерируется сервисом")
    amount: float = Field(..., gt=0, description="Сумма транзакции, должна быть > 0")
    from_account: str = Field(..., pattern=ACCOUNT_REGEX, description="ID счета отправителя, например ACC123456")
    to_account: str = Field(..., pattern=ACCOUNT_REGEX, description="ID счета получателя, например ACC654321")
    timestamp: datetime = Field(..., description="ISO datetime, не может быть в будущем")
    type: TransactionType

    # Опциональные поля из датасета
    merchant_category: Optional[str] = None
    location: Optional[str] = None
    device_used: Optional[str] = None
    ip_address: Optional[str] = None
    device_hash: Optional[str] = None
    timestamp: datetime
    sender_account: str
    receiver_account: str
    amount: float
    transaction_type: str
    merchant_category: Optional[str] = None
    location: Optional[str] = None
    device_used: Optional[str] = None
    time_since_last_transaction: Optional[float] = None
    spending_deviation_score: Optional[float] = None
    velocity_score: Optional[float] = None
    geo_anomaly_score: Optional[float] = None
    payment_channel: Optional[str] = None
    ip_address: Optional[str] = None
    device_hash: Optional[str] = None

    def to_internal(self) -> 'TransactionCreate':
        """
        Конвертация входящей транзакции во внутренний формат.
        correlation_id не устанавливаем, это делается на уровне сервиса.
        """
        # Генерируем ID из комбинации полей для идемпотентности
        unique_id = f"{self.timestamp.isoformat()}-{self.sender_account}-{self.receiver_account}-{self.amount}"
        
        return TransactionCreate(
            id=unique_id,  # детерминированный ID для идемпотентности
            amount=self.amount,
            from_account=self.sender_account,
            to_account=self.receiver_account,
            timestamp=self.timestamp,
            type=self.transaction_type,
            merchant_category=self.merchant_category,
            location=self.location,
            device_used=self.device_used,
            ip_address=self.ip_address,
            device_hash=self.device_hash
        )


class TransactionBatch(BaseModel):
    """Схема для массива входящих транзакций"""
    transactions: List[IncomingTransaction]

    model_config = ConfigDict(
        json_schema_extra={
            "example": [{
                "timestamp": "2023-08-22T09:22:43.516168",
                "sender_account": "ACC877572",
                "receiver_account": "ACC388389",
                "amount": 343.78,
                "transaction_type": "withdrawal",
                "merchant_category": "utilities",
                "location": "Tokyo",
                "device_used": "mobile",
                "time_since_last_transaction": None,
                "spending_deviation_score": -0.21,
                "velocity_score": 3,
                "geo_anomaly_score": 0.22,
                "payment_channel": "card",
                "ip_address": "13.101.214.112",
                "device_hash": "D8536477"
            }]
        }
    )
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