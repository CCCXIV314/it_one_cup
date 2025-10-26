import asyncio
import uvicorn
import logging
from fastapi import FastAPI, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from sqlalchemy import text

from app.api.v1.endpoints import transactions as tx_router_pkg, rules as rules_router_pkg, admin as admin_router_pkg, webhooks as webhooks_router_pkg, notifications as notifications_router_pkg
from app.api import logs, metrics, stream, export
from app.core.database import AsyncSessionLocal, engine, Base
from app.utils.metrics_middleware import metrics_middleware  # your middleware
from app.core.config import settings
from app.services.rules_reload import RulesReloader
from app.services.rules_engine import RulesEngine
from app.utils.logger import logger
# workers
from app.workers.transaction_worker import start_transaction_worker
from app.workers.notification_worker import start_notification_worker
# Telegram bot
from app.services.telegram_bot import start_telegram_bot

# logger = logging.getLogger(__name__)

app = FastAPI(title="Fraud Detection Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# logger.info("Graylog test message from worker")

# Register metrics middleware
app.middleware("http")(metrics_middleware)

app.include_router(tx_router_pkg.router, prefix="/api/v1/transactions", tags=["transactions"])
app.include_router(rules_router_pkg.router, prefix="/api/v1/rules", tags=["rules"])
app.include_router(admin_router_pkg.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(webhooks_router_pkg.router, prefix="/api/v1/webhooks", tags=["webhooks"])
app.include_router(notifications_router_pkg.router, prefix="/api/v1/notifications", tags=["notifications"])

app.include_router(logs.router)
app.include_router(metrics.router)
app.include_router(stream.router)
app.include_router(export.router)

# Монтируем статические файлы
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/api/v1/admin/", StaticFiles(directory="app/static"), name="admin_static")

@app.get("/metrics")
async def metrics():
    data = generate_latest()
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)

# создаём один shared экземпляр движка правил
rules_engine = RulesEngine()
# переменная реулоадера будет создана в startup и записана в app.state
# (или в модульную переменную)

# On startup: create tables (async) and start workers
@app.on_event("startup")
async def on_startup():
    try:
        # Один контекст соединения для create_all и ALTER'ов,
        # чтобы не обращаться к закрытому соединению
        async with engine.begin() as conn:
            # checkfirst=True предотвращает попытку CREATE если объект уже существует
            try:
                await conn.run_sync(Base.metadata.create_all, checkfirst=True)
                logger.info("Database metadata checked/created (checkfirst=True).")
            except Exception as create_err:
                # Проверяем, если это ошибка дублирования последовательности
                if "metrics_id_seq" in str(create_err) and "already exists" in str(create_err):
                    logger.warning("Metrics sequence already exists, continuing startup")
                else:
                    # Если это другая ошибка, перебрасываем её
                    raise create_err

            # Ensure notifications table has all required columns (idempotent)
            try:
                alter_statements = [
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS sent_at TIMESTAMPTZ",
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS delivery_latency_ms INTEGER",
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS chat_id VARCHAR",
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS channel VARCHAR",
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS target VARCHAR",
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
                    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS payload JSONB",
                ]
                for stmt in alter_statements:
                    await conn.execute(text(stmt))
                logger.info("Notifications table columns ensured via ALTER IF NOT EXISTS")
            except Exception as e:
                logger.exception("Failed ensuring notifications columns: %s", e)

            # Ensure transactions table has updated_at column (idempotent)
            try:
                await conn.execute(text("ALTER TABLE transactions_table ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ"))
                logger.info("Transactions table ensured updated_at column")
            except Exception as e:
                logger.exception("Failed ensuring transactions updated_at column: %s", e)

            # Ensure transactions table has reviewed_at column (idempotent)
            try:
                await conn.execute(text("ALTER TABLE transactions_table ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ"))
                logger.info("Transactions table ensured reviewed_at column")
            except Exception as e:
                logger.exception("Failed ensuring transactions reviewed_at column: %s", e)

    # Telegram bot disabled
    # asyncio.create_task(run_bot())
    # logger.info("Telegram bot started")
    except Exception as e:
        # логируем подробности и пробрасываем исключение, чтобы знали причину старта
        logger.exception("Failed to create/check database schema on startup: %s", e)
        # опционально: reraise, чтобы FastAPI продолжил считать startup failed
        raise

    # 2) предварительная загрузка правил (нужен async DB-сессия)
    async with AsyncSessionLocal() as session:
        await rules_engine.load_rules(session)

    # 3) создаём callback, который открыт сессии и вызывает reload_rules
    async def _reload_cb(payload: dict):
        async with AsyncSessionLocal() as session:
            await rules_engine.reload_rules(payload, session)

    # 4) стартуем RulesReloader (подписчик Redis)
    rules_reloader = RulesReloader(settings.REDIS_URL, _reload_cb)
    await rules_reloader.start()

    # 5) сохраняем в app.state для доступа в shutdown и (при желании) других местах
    app.state.rules_engine = rules_engine
    app.state.rules_reloader = rules_reloader

    # 6) стартуем воркеры и передаём rules_engine (shared)
    # используем create_task чтобы не блокировать startup
    asyncio.create_task(start_transaction_worker(rules_engine))
    asyncio.create_task(start_notification_worker())
    
    # 7) стартуем Telegram бота только в главном процессе (worker_id = 0)
    import os
    worker_id = os.getenv("WORKER_ID", "0")
    if worker_id == "0":
        asyncio.create_task(start_telegram_bot())

@app.on_event("shutdown")
async def on_shutdown():
    # остановить reloader аккуратно
    rr = getattr(app.state, "rules_reloader", None)
    if rr:
        await rr.stop()

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)