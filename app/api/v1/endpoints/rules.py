from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.rule import RuleCreate, RuleResponse, RuleUpdate
from app.core.database import get_db
from app.crud.rule import create_rule, get_rules, get_rule, update_rule, toggle_rule
from app.services.rules_validator import validate_rule_payload

router = APIRouter()

@router.post("/", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule_endpoint(rule: RuleCreate, user: str = "admin", db: AsyncSession = Depends(get_db)):
    # validate rule config syntax
    try:
        validate_rule_payload({"type": rule.type, "config": rule.config})
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e))
    r = await create_rule(db, rule, user)
    return r

@router.get("/", response_model=List[RuleResponse])
async def list_rules(skip: int = 0, limit: int = 100, db: AsyncSession = Depends(get_db)):
    return await get_rules(db, skip=skip, limit=limit)

@router.get("/{rule_id}", response_model=RuleResponse)
async def get_rule_endpoint(rule_id: int, db: AsyncSession = Depends(get_db)):
    r = await get_rule(db, rule_id)
    if not r:
        raise HTTPException(status_code=404, detail="Rule not found")
    return r

@router.put("/{rule_id}", response_model=RuleResponse)
async def update_rule_endpoint(rule_id: int, rule_update: RuleUpdate, user: str = "admin", db: AsyncSession = Depends(get_db)):
    # validate updated config if present
    if rule_update.config is not None:
        try:
            validate_rule_payload({"type": rule_update.type or "threshold", "config": rule_update.config})
        except Exception as e:
            raise HTTPException(status_code=422, detail=str(e))
    updated = await update_rule(db, rule_id, rule_update.dict(exclude_none=True), user)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule not found")
    return updated

@router.post("/{rule_id}/toggle")
async def toggle_rule_endpoint(rule_id: int, enabled: bool, user: str = "admin", db: AsyncSession = Depends(get_db)):
    await toggle_rule(db, rule_id, enabled, user)
    return {"status": "toggled"}

@router.delete("/{rule_id}", status_code=204)
async def delete_rule_endpoint(rule_id: int, user: str = "admin", db: AsyncSession = Depends(get_db)):
    # soft delete or hard delete depending on your model; here try hard delete
    r = await get_rule(db, rule_id)
    if not r:
        raise HTTPException(status_code=404, detail="Rule not found")
    await db.delete(r)
    await db.commit()
    return None