from fastapi import APIRouter, Request, HTTPException
from typing import Dict, Any
from app.utils.logger import logger

router = APIRouter()

@router.post("/alerts")
async def receive_webhook_alert(request: Request):
    """
    Webhook endpoint для получения алертов от внешних систем
    Этот endpoint может использоваться как демонстрация работы webhook канала
    """
    try:
        payload = await request.json()
        logger.info("Received webhook alert", extra={
            "payload": payload,
            "headers": dict(request.headers),
            "client_host": request.client.host if request.client else "unknown"
        })
        
        # Здесь можно добавить логику обработки webhook алертов
        # Например, пересылка в другие системы, дополнительная обработка и т.д.
        
        return {
            "status": "received",
            "message": "Alert webhook processed successfully",
            "timestamp": payload.get("metadata", {}).get("created_at")
        }
        
    except Exception as e:
        logger.error(f"Failed to process webhook alert: {e}")
        raise HTTPException(status_code=400, detail=f"Failed to process webhook: {e}")

@router.get("/alerts/test")
async def test_webhook():
    """
    Тестовый endpoint для проверки работы webhook системы
    """
    return {
        "status": "ok",
        "message": "Webhook endpoint is working",
        "webhook_url": "POST /api/v1/webhooks/alerts"
    }