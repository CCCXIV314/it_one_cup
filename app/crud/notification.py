from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from datetime import datetime, timedelta
import json

from app.models.notification import Notification  # ORM model
from app.schemas.notification import NotificationCreate  # pydantic schema

from datetime import datetime

async def create_notification(session: AsyncSession, notif: NotificationCreate) -> Notification:
    # Гарантируем корректные начальные поля для воркера: статус pending и ближайшее время попытки
    payload = notif.dict()
    # Проставим провайдера по каналу для наглядности
    provider = payload.get("channel")
    db_notif = Notification(
        tx_id=payload.get("tx_id"),
        provider=provider,
        status="pending",
        attempts=payload.get("attempts", 0) or 0,
        last_error=None,
        next_try_at=datetime.utcnow(),
        chat_id=payload.get("target") if provider == "telegram" else None,
        channel=payload.get("channel"),
        target=payload.get("target"),
        payload=payload.get("payload"),
    )
    session.add(db_notif)
    await session.commit()
    await session.refresh(db_notif)
    return db_notif

async def update_notification_status(session: AsyncSession, notif_id: int, status: str, sent_at: datetime = None, delivery_latency_ms: int = None, last_error: str = None):
    values = {
        "status": status,
        "updated_at": datetime.utcnow()
    }
    if sent_at is not None:
        values["sent_at"] = sent_at
    if delivery_latency_ms is not None:
        values["delivery_latency_ms"] = delivery_latency_ms
    if last_error is not None:
        values["last_error"] = last_error
    stmt = update(Notification).where(Notification.id == notif_id).values(**values)
    await session.execute(stmt)
    await session.commit()

# 2) Альтернативная простая выборка без claim (менее безопасно при concurrency)
async def fetch_pending_notifications(session: AsyncSession, limit: int = 50):
    now = datetime.utcnow()
    q = select(Notification).where(
        Notification.status == "pending",
        Notification.next_try_at <= now
    ).order_by(Notification.next_try_at).limit(limit)
    res = await session.execute(q)
    return res.scalars().all()

# 3) Mark as sent (wrapper)
async def mark_notification_sent(session: AsyncSession, notif_id: int, delivery_latency_ms: int = None):
    await update_notification_status(session, notif_id, status="sent", sent_at=datetime.utcnow(), delivery_latency_ms=delivery_latency_ms)

async def mark_notification_failed(session: AsyncSession, notif_id: int, last_error: str, attempts: int):
    # compute next_try_at using exponential backoff
    backoff_seconds = (2 ** (attempts - 1)) * 1  # simple backoff base 1s, could use settings
    next_try = datetime.utcnow() + timedelta(seconds=int(backoff_seconds))
    stmt = update(Notification).where(Notification.id == notif_id).values(
        status="pending" if attempts < 5 else "failed",
        attempts=attempts,
        last_error=last_error,
        next_try_at=next_try,
        updated_at=datetime.utcnow()
    )
    await session.execute(stmt)
    await session.commit()

async def get_pending_notifications(session: AsyncSession, limit: int = 50):
    q = select(Notification).where(Notification.status == "pending")
    res = await session.execute(q)
    return res.scalars().all()