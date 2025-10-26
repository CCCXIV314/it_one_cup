# api/stream.py
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from app.services.loki_client import LokiClient
from app.core.config import settings # SSE_POLL_INTERVAL_MS

import asyncio
import json
import time

router = APIRouter()
loki = LokiClient()

async def _sse_generator(request: Request, query: str):
    """
    SSE реализация на базе polling Loki с поддержкой курсора постраничной выборки.
    - Первичный запрос: короткое «праймирование» последней секунды
    - Далее: использование cursor для непрерывной последовательной выдачи (без пропусков при одинаковых ts)
    - Остановка при отключении клиента
    """
    last_ns = None  # точка продолжения в наносекундах
    page_limit = 200

    while True:
        # Завершаем, если клиент отключился
        try:
            if await request.is_disconnected():
                break
        except Exception:
            # В сомнительных случаях продолжаем, чтобы не ронять поток по несущественным ошибкам
            pass

        try:
            # Если есть last_ns — продолжаем с него, иначе праймируем последние ~1-5 секунд
            now_ms = int(time.time() * 1000)
            if last_ns is not None:
                start_ms = last_ns // 1_000_000  # перевод ns -> ms для совместимости с клиентом
                res = await loki.query_range(query=query, start=start_ms, end=now_ms, limit=page_limit, direction="FORWARD")
            else:
                start_ms = max(0, now_ms - 1000)
                res = await loki.query_range(query=query, start=start_ms, end=now_ms, limit=page_limit, direction="FORWARD")

            logs = res.get("logs", [])
            # Отдаём только новые записи с точностью до наносекунд
            for l in logs:
                ts_ns = l.get("ts_ns")
                if ts_ns is None:
                    # fallback — совместимость, если клиент не вернул ns
                    yield f"data: {json.dumps(l)}\n\n"
                    continue
                if last_ns is None or ts_ns >= last_ns:
                    yield f"data: {json.dumps(l)}\n\n"

            # Обновляем позицию на следующий старт в ns (последняя запись + 1нс)
            next_start_ns = res.get("next_start_ns")
            if next_start_ns:
                last_ns = next_start_ns

            # Если страница заполнена — продолжим сразу, чтобы «протянуть» хвост без задержки
            if len(logs) == page_limit:
                continue

        except Exception:
            # При ошибке ждём и пробуем снова
            pass

        await asyncio.sleep(settings.SSE_POLL_INTERVAL_MS / 1000.0)

@router.get("/api/logs/stream")
async def logs_stream(request: Request, query: str = None):
    """
    SSE stream of logs. If query not provided, stream all recent logs (not recommended in prod).
    """
    if not query:
        query = '{job="app"}'  # default filter — adjust as needed
    headers = {"Cache-Control": "no-cache"}
    return StreamingResponse(_sse_generator(request, query), media_type="text/event-stream", headers=headers)