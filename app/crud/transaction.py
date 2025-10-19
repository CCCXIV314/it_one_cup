from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from datetime import datetime
import json

from app.models.transaction import Transaction  # ORM model
from app.schemas.transaction import TransactionCreate  # pydantic schema

async def create_transaction(session: AsyncSession, tx: TransactionCreate, correlation_id: str) -> Transaction:
    # idempotent insert: ON CONFLICT DO NOTHING
    values = {
        "id": tx.id,
        "correlation_id": correlation_id,
        "payload": tx.dict(),
        "status": "queued",
        "created_at": datetime.utcnow()
    }
    stmt = pg_insert(Transaction).values(**values).on_conflict_do_nothing(index_elements=["id"])
    await session.execute(stmt)
    await session.commit()

    # return the transaction (existing or new)
    q = select(Transaction).where(Transaction.id == tx.id)
    res = await session.execute(q)
    return res.scalars().first()

async def update_status(session: AsyncSession, tx_id: str, status: str, result: Optional[Dict[str, Any]] = None):
    values = {"status": status, "updated_at": datetime.utcnow()}
    if result is not None:
        values["result"] = result
    if status == "done":
        values["processed_at"] = datetime.utcnow()
    stmt = update(Transaction).where(Transaction.id == tx_id).values(**values)
    await session.execute(stmt)
    await session.commit()

async def get_transaction(session: AsyncSession, tx_id: str) -> Optional[Transaction]:
    q = select(Transaction).where(Transaction.id == tx_id)
    res = await session.execute(q)
    return res.scalars().first()

async def get_transactions(session: AsyncSession, skip: int = 0, limit: int = 100, status: Optional[str] = None) -> List[Transaction]:
    q = select(Transaction)
    if status:
        q = q.where(Transaction.status == status)
    q = q.offset(skip).limit(limit).order_by(Transaction.created_at.desc())
    res = await session.execute(q)
    return res.scalars().all()

async def upsert_transaction_result(session: AsyncSession, tx_payload: Dict[str, Any], result: Dict[str, Any]):
    """
    Used by worker: write transaction processing result (status, result, reasons, etc.)
    """
    tx_id = tx_payload.get("id")
    values = {
        "id": tx_id,
        "correlation_id": tx_payload.get("correlation_id"),
        "payload": tx_payload,
        "status": "alerted" if result.get("alert") else "done",
        "result": result,
        "processed_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    stmt = pg_insert(Transaction).values(**values).on_conflict_do_update(
        index_elements=["id"],
        set_=values
    )
    await session.execute(stmt)
    await session.commit()
    q = select(Transaction).where(Transaction.id == tx_id)
    res = await session.execute(q)
    return res.scalars().first()