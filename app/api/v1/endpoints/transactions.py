from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ....services.ingestion import ingest_transaction
from ....schemas.transaction import TransactionCreate, TransactionResponse
from ....crud.transaction import get_transaction, get_transactions
from ....core.database import get_db

router = APIRouter()

@router.post("/", response_model=TransactionResponse)
async def create_transaction(tx: TransactionCreate, db: Session = Depends(get_db)):
    try:
        result = await ingest_transaction(tx, db)
        return TransactionResponse(**result, status="queued")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

@router.get("/{tx_id}")
def read_transaction(tx_id: str, db: Session = Depends(get_db)):
    tx = get_transaction(db, tx_id)
    if not tx:
        raise HTTPException(404, "Not found")
    return tx

@router.get("/")
def list_transactions(status: str = None, skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return get_transactions(db, skip, limit, status)