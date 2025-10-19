from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from datetime import datetime, timedelta
import json

from app.models.notification import Notification  # ORM model
from app.schemas.notification import NotificationCreate  # pydantic schema

async def create_notification(session: AsyncSession, notif: NotificationCreate) -> Notification:
    db_notif = Notification(**notif.dict())
    session.add(db_notif)
    await session.commit()
    await session.refresh(db_notif)
    return db_notif

async def update_notification_status(session: AsyncSession, notif_id: int, status: str, sent_at: Optional[datetime]=None, latency_ms: Optional[int]=None):
    stmt = update(Notification).where(Notification.id == notif_id).values(
        status=status,
        sent_at=sent_at,
        delivery_latency_ms=latency_ms,
        updated_at=datetime.utcnow()
    )
    await session.execute(stmt)
    await session.commit()

async def fetch_pending_notifications(session: AsyncSession, limit: int = 50):
    """
    Select notifications that are pending and ready to be retried (next_try_at <= now)
    """
    now = datetime.utcnow()
    q = select(Notification).where(
        Notification.status == "pending",
        Notification.next_try_at <= now
    ).order_by(Notification.created_at).limit(limit)
    res = await session.execute(q)
    return res.scalars().all()

async def mark_notification_sent(session: AsyncSession, notif_id: int):
    await update_notification_status(session, notif_id, status="sent", sent_at=datetime.utcnow())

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