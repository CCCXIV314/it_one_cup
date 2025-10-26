from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional, Dict, Any

from ....core.database import get_db
from ....models.notification import Notification


router = APIRouter()


def _extract_message(n: Notification) -> Optional[str]:
    payload = getattr(n, "payload", None) or {}
    if isinstance(payload, dict):
        # Telegram
        if n.channel == "telegram":
            msg = payload.get("message")
            if msg:
                return str(msg)
        # Webhook fallback summary
        tx = payload.get("transaction") or {}
        det = payload.get("detection") or {}
        rules = ",".join(det.get("triggered_rules") or [])
        if tx:
            return f"Fraud alert for tx {tx.get('id')} amount={tx.get('amount')} rules={rules}"
    return None


@router.get("/by-tx/{tx_id}")
async def get_notification_by_tx(tx_id: str, db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Возвращает последний текст уведомления по транзакции (предпочтительно из Telegram)."""
    # Сначала пробуем найти telegram
    q = (
        select(Notification)
        .where(Notification.tx_id == tx_id, Notification.channel == "telegram")
        .order_by(Notification.id.desc())
        .limit(1)
    )
    res = await db.execute(q)
    n = res.scalars().first()
    if n:
        msg = _extract_message(n)
        return {"tx_id": tx_id, "notification_id": n.id, "channel": n.channel, "message": msg or ""}

    # Иначе любой канал
    q2 = (
        select(Notification)
        .where(Notification.tx_id == tx_id)
        .order_by(Notification.id.desc())
        .limit(1)
    )
    res2 = await db.execute(q2)
    n2 = res2.scalars().first()
    if not n2:
        raise HTTPException(status_code=404, detail="Notification not found for transaction")
    msg2 = _extract_message(n2)
    return {"tx_id": tx_id, "notification_id": n2.id, "channel": n2.channel, "message": msg2 or ""}
