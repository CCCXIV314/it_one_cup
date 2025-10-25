from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func, case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from datetime import datetime
import json

from app.models.transaction import Transaction  # ORM model
from app.schemas.transaction import TransactionCreate  # pydantic schema

async def create_transaction(session: AsyncSession, tx: TransactionCreate, correlation_id: str) -> Transaction:
    """
    Создает новую транзакцию или возвращает существующую.
    
    Args:
        session: AsyncSession для работы с БД
        tx: Данные транзакции
        correlation_id: Идентификатор корреляции (всегда должен быть не None)
    
    Returns:
        Transaction: Созданная или существующая транзакция
    """
    # Проверяем существующую транзакцию по tx_id
    existing = await get_transaction(session, tx.id)
    if existing:
        return existing

    # Создаем новую запись с переданным correlation_id
    # ВАЖНО: payload должен быть JSON-сериализуемым (datetime -> ISO-строки)
    payload = tx.model_dump(mode="json")
    payload["correlation_id"] = correlation_id

    values = {
        "tx_id": tx.id,
        "correlation_id": correlation_id,  # Используем переданный correlation_id
        "payload": payload,
        "status": "queued",
        "created_at": datetime.utcnow()
    }
    
    stmt = pg_insert(Transaction).values(**values).on_conflict_do_nothing(index_elements=["tx_id"])
    await session.execute(stmt)
    await session.commit()

    # Возвращаем созданную запись
    q = select(Transaction).where(Transaction.tx_id == tx.id)
    res = await session.execute(q)
    return res.scalars().first()

async def update_status(session: AsyncSession, tx_id: str, status: str, result: Optional[Dict[str, Any]] = None):
    now = datetime.utcnow()
    values = {"status": status, "updated_at": now}
    if result is not None:
        values["result"] = result
    if status == "done":
        values["processed_at"] = now
    if status == "processing":
        values["processing_started_at"] = now
    stmt = update(Transaction).where(Transaction.tx_id == tx_id).values(**values)
    await session.execute(stmt)
    await session.commit()

async def get_transaction(session: AsyncSession, tx_id: str) -> Optional[Transaction]:
    q = select(Transaction).where(Transaction.tx_id == tx_id)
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
    # tx_payload в воркере приходит из Redis payload и имеет ключ 'id',
    # а не 'tx_id'. Поддержим оба варианта для совместимости.
    tx_id = tx_payload.get("tx_id") or tx_payload.get("id")
    values = {
        "tx_id": tx_id,
        "payload": tx_payload,
        "status": "alerted" if result.get("alert") else "done",
        "result": result,
        "processed_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    stmt = pg_insert(Transaction).values(**values).on_conflict_do_update(
        index_elements=["tx_id"],
        set_=values
    )
    await session.execute(stmt)
    await session.commit()
    q = select(Transaction).where(Transaction.tx_id == tx_id)
    res = await session.execute(q)
    return res.scalars().first()

async def mark_reviewed(session: AsyncSession, tx_id: str):
    """Set reviewed_at (and updated_at) to now for a transaction."""
    stmt = update(Transaction).where(Transaction.tx_id == tx_id).values(
        reviewed_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    await session.execute(stmt)
    await session.commit()

async def get_status_stats(session: AsyncSession) -> Dict[str, Any]:
    """Return aggregated counts by status and reviewed flag."""
    q = select(
        func.sum(case((Transaction.status == "processing", 1), else_=0)).label("processing"),
        func.sum(case((Transaction.status == "done", 1), else_=0)).label("done"),
        func.sum(case((Transaction.status == "alerted", 1), else_=0)).label("alerted"),
        func.sum(case((Transaction.reviewed_at.is_not(None), 1), else_=0)).label("reviewed"),
        func.count().label("total"),
    )
    res = await session.execute(q)
    row = res.one()
    # SQLAlchemy Row supports mapping access; ensure ints
    return {
        "processing": int(row.processing or 0),
        "done": int(row.done or 0),
        "alerted": int(row.alerted or 0),
        "reviewed": int(row.reviewed or 0),
        "total": int(row.total or 0),
    }