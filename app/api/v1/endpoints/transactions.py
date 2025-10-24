from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from datetime import datetime
from ....services.ingestion import ingest_transaction
from ....schemas.transaction import TransactionCreate, TransactionResponse, TransactionBatch, IncomingTransaction
from ....crud.transaction import get_transaction, get_transactions
from ....core.database import get_db
from ....utils.logger import logger

router = APIRouter()

@router.post("/", response_model=List[TransactionResponse])
async def create_transactions(batch: TransactionBatch, db: AsyncSession = Depends(get_db)):
    """
    Принимает массив транзакций в формате:
    [
        {
            "transaction_id": "T100000",
            "timestamp": "2023-08-22T09:22:43.516168",
            "sender_account": "ACC877572",
            "receiver_account": "ACC388389",
            "amount": 343.78,
            "transaction_type": "withdrawal",
            ...
        }
    ]
    
    Для каждой транзакции:
    1. Сохраняем исходный transaction_id
    2. Генерируем correlation_id для внутренней трассировки
    3. Сохраняем в базу и ставим в очередь
    """
    responses = []
    for incoming_tx in batch.transactions:
        try:
            # Конвертируем входящий формат во внутренний
            internal_tx = incoming_tx.to_internal()
            
            # ingest_transaction сгенерирует correlation_id
            result = await ingest_transaction(internal_tx, db)
            # result уже содержит корректный статус (queued/exists/etc.)
            responses.append(TransactionResponse(**result))
            
        except HTTPException as he:
            responses.append(TransactionResponse(
                id=incoming_tx.transaction_id,
                status="error",
                result={"error": str(he.detail)}
            ))
        except Exception as e:
            logger.error("Unexpected error processing transaction", 
                        extra={"error": str(e), "tx_id": incoming_tx.transaction_id})
            responses.append(TransactionResponse(
                id=incoming_tx.transaction_id,
                status="error",
                result={"error": "Internal server error"}
            ))
    
    return responses

@router.get("/{tx_id}")
async def read_transaction(tx_id: str, db: AsyncSession = Depends(get_db)):
    """
    Получить информацию о конкретной транзакции по её id
    """
    tx = await get_transaction(db, tx_id)
    if not tx:
        raise HTTPException(
            status_code=404,
            detail=f"Transaction {tx_id} not found"
        )
    return tx

@router.get("/")
async def list_transactions(
    status: str = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """
    Получить список транзакций с опциональной фильтрацией по статусу
    и поддержкой пагинации
    """
    return await get_transactions(db, skip, limit, status)