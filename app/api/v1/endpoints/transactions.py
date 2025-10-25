from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional, Dict, Any
from datetime import datetime
from ....services.ingestion import ingest_transaction
from ....schemas.transaction import TransactionCreate, TransactionResponse, TransactionBatch, IncomingTransaction
from ....crud.transaction import get_transaction, get_transactions, mark_reviewed, get_status_stats
from ....core.database import get_db
from ....utils.logger import logger
from ....services.loki_client import LokiClient
from ....core.config import settings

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

@router.get("/stats")
async def transactions_stats(db: AsyncSession = Depends(get_db)):
    """Aggregated statistics by status and reviewed flag."""
    return await get_status_stats(db)

@router.get("/{tx_id}")
async def read_transaction(tx_id: str, db: AsyncSession = Depends(get_db)):
    """
    Получить информацию о конкретной транзакции по её id,
    а также структурированные логи (из Loki), отфильтрованные по correlation_id/tx_id.
    """
    tx = await get_transaction(db, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail=f"Transaction {tx_id} not found")

    # mark as reviewed (user viewed details)
    try:
        await mark_reviewed(db, tx_id)
        # refetch to reflect reviewed_at in response
        tx = await get_transaction(db, tx_id)
    except Exception as e:
        logger.warning("Failed to mark reviewed", extra={"tx_id": tx_id, "error": str(e)})

    # Формируем LogQL-запрос: ищем по correlation_id если есть, иначе по tx_id
    loki = LokiClient()
    logs: List[Dict[str, Any]] = []
    try:
        # Базовый селектор по job (см. promtail-config.yaml)
        selector = '{job="app"}'
        # Пайплайн парсер JSON и фильтр по полям
        if getattr(tx, "correlation_id", None):
            query = f"{selector} | json | correlation_id=\"{tx.correlation_id}\""
        else:
            query = f"{selector} | json | tx_id=\"{tx_id}\""

        # Опционально ограничим окно по времени: от created_at - 1 час до сейчас
        start_ms = None
        try:
            if getattr(tx, "created_at", None):
                start_ms = int(tx.created_at.timestamp() * 1000) - 3600 * 1000
        except Exception:
            start_ms = None

        resp = await loki.query_range(query=query, start=start_ms, limit=settings.LOGS_DEFAULT_LIMIT)
        raw_logs: List[Dict[str, Any]] = resp.get("logs", [])

        # Нормализация timestamp и дедупликация дубликатов из разных источников (stdout + file)
        def _normalize_ts(entry: Dict[str, Any]) -> int:
            js = entry.get("json") or {}
            js_ts = js.get("timestamp")
            if isinstance(js_ts, (int, float)):
                try:
                    return int(js_ts * 1000)
                except Exception:
                    pass
            ts_val = entry.get("ts")
            try:
                return int(ts_val)
            except Exception:
                return 0

        seen = set()
        deduped: List[Dict[str, Any]] = []
        for e in raw_logs:
            # Ключ дубликата — строка сообщения; при желании можно расширить до (msg, lineno)
            key = e.get("msg") or repr(e.get("json"))
            if key in seen:
                continue
            seen.add(key)
            e["ts"] = _normalize_ts(e)
            deduped.append(e)

        deduped.sort(key=lambda x: x.get("ts", 0))
        logs = deduped
    except Exception as e:
        # Не валим эндпоинт, просто возвращаем транзакцию без логов
        logger.warning("Failed to fetch logs from Loki", extra={"tx_id": tx_id, "error": str(e)})
        logs = []

    # Возвращаем объединённую структуру
    return {
        "transaction": {
            "tx_id": tx.tx_id,
            "correlation_id": tx.correlation_id,
            "status": tx.status,
            "payload": tx.payload,
            "created_at": getattr(tx, "created_at", None),
            "updated_at": getattr(tx, "updated_at", None),
            "processed_at": getattr(tx, "processed_at", None),
            "result": getattr(tx, "result", None),
        },
        "logs": logs
    }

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