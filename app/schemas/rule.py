from pydantic import BaseModel, validator
from typing import Dict, Any, Optional, List

class RuleCreate(BaseModel):
    name: str
    type: str  # threshold, pattern, composite, ml
    config: Dict[str, Any]
    priority: int = 100
    enabled: bool = True

    @validator('type')
    def valid_type(cls, v):
        if v not in ['threshold', 'pattern', 'composite', 'ml']:
            raise ValueError('Invalid rule type')
        return v

class RuleUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    priority: Optional[int] = None
    enabled: Optional[bool] = None

    @validator("type")
    def valid_type(cls, v):
        if v and v not in ["threshold", "pattern", "composite", "ml"]:
            raise ValueError("Invalid rule type")
        return v

    class Config:
        from_attributes = True

class RuleResponse(BaseModel):
    id: int
    name: str
    type: str
    config: Dict[str, Any]
    enabled: bool
    priority: int

    class Config:
        from_attributes = True