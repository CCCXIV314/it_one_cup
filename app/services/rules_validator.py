from pydantic import BaseModel, validator, ValidationError
from typing import Any, Dict, List

class ThresholdConfig(BaseModel):
    field: str
    op: str
    value: float

    @validator("op")
    def op_allowed(cls, v):
        if v not in (">", ">=", "<", "<=", "=", "==", "!="):
            raise ValueError("unsupported operator")
        return v

class PatternConfig(BaseModel):
    field: str
    agg: str  # e.g., count, sum
    window_minutes: int
    threshold: float
    op: str

    @validator("agg")
    def agg_allowed(cls, v):
        if v not in ("count","sum","avg"):
            raise ValueError("unsupported agg")
        return v

class CompositeConfig(BaseModel):
    op: str
    children: List[Dict[str, Any]]

    @validator("op")
    def op_allowed(cls, v):
        if v not in ("AND","OR","NOT"):
            raise ValueError("unsupported composite op")
        return v

def validate_rule_payload(rule_payload: dict):
    """
    rule_payload: {"type": "threshold"|"pattern"|"composite", "config": {...}}
    Raises ValidationError on invalid
    """
    rtype = rule_payload.get("type")
    cfg = rule_payload.get("config")
    if rtype == "threshold":
        ThresholdConfig.parse_obj(cfg)
    elif rtype == "pattern":
        PatternConfig.parse_obj(cfg)
    elif rtype == "composite":
        # recursive check of children
        comp = CompositeConfig.parse_obj(cfg)
        for child in comp.children:
            # child must contain type/config
            validate_rule_payload(child)
    else:
        raise ValidationError(f"Unknown rule type: {rtype}")
    return True
