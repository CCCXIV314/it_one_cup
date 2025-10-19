from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from datetime import datetime, timedelta
from ....models.transaction import Transaction
from ....core.database import get_db

router = APIRouter()

@router.get("/")
def get_metrics(period_days: int = 7, db: Session = Depends(get_db)):
    end = datetime.utcnow()
    start = end - timedelta(days=period_days)
    query = db.query(
        func.count().filter(Transaction.status == "processed").label("processed"),
        func.count().filter(Transaction.status == "alerted").label("alerted"),
        func.count().filter(Transaction.status == "reviewed").label("reviewed")  # Assume reviewed flag
    ).filter(Transaction.created_at >= start)
    return query.first()