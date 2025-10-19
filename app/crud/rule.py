from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from datetime import datetime
import json
import redis.asyncio as redis

from app.models.rule import Rule, RuleHistory
from app.schemas.rule import RuleCreate  # pydantic schema
from app.core.config import settings

REDIS = None

def _get_redis():
    global REDIS
    if REDIS is None:
        REDIS = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return REDIS

async def create_rule(session: AsyncSession, rule: RuleCreate, user: str) -> Rule:
    db_rule = Rule(**rule.dict())
    session.add(db_rule)
    await session.commit()
    await session.refresh(db_rule)

    history = RuleHistory(rule_id=db_rule.id, action="create", changed_by=user, diff=db_rule.config if hasattr(db_rule, "config") else None)
    session.add(history)
    await session.commit()

    # publish to Redis for hot-reload
    r = _get_redis()
    await r.publish("rules:updates", json.dumps({"rule_id": db_rule.id, "action": "create"}))
    return db_rule

async def get_rules(session: AsyncSession, skip: int = 0, limit: int = 100) -> List[Rule]:
    q = select(Rule).offset(skip).limit(limit).order_by(Rule.priority)
    res = await session.execute(q)
    return res.scalars().all()

async def get_rule(session: AsyncSession, rule_id: int) -> Optional[Rule]:
    q = select(Rule).where(Rule.id == rule_id)
    res = await session.execute(q)
    return res.scalars().first()

async def update_rule(session: AsyncSession, rule_id: int, rule_update: Dict[str, Any], user: str) -> Optional[Rule]:
    # update
    stmt = update(Rule).where(Rule.id == rule_id).values(**rule_update, updated_at=datetime.utcnow())
    await session.execute(stmt)
    await session.commit()

    # history
    history = RuleHistory(rule_id=rule_id, action="update", changed_by=user, diff=rule_update)
    session.add(history)
    await session.commit()

    # publish
    r = _get_redis()
    await r.publish("rules:updates", json.dumps({"rule_id": rule_id, "action": "update"}))

    return await get_rule(session, rule_id)

async def toggle_rule(session: AsyncSession, rule_id: int, enabled: bool, user: str):
    stmt = update(Rule).where(Rule.id == rule_id).values(enabled=enabled, updated_at=datetime.utcnow())
    await session.execute(stmt)
    await session.commit()
    action = "enable" if enabled else "disable"
    history = RuleHistory(rule_id=rule_id, action=action, changed_by=user)
    session.add(history)
    await session.commit()
    r = _get_redis()
    await r.publish("rules:updates", json.dumps({"rule_id": rule_id, "action": action}))