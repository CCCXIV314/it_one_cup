import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from pythonjsonlogger import jsonlogger
from app.core.config import settings

# Создаем директорию для логов, если её нет
LOG_DIR = Path("/app/logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Путь к файлу лога
LOG_FILE = LOG_DIR / "fraud_service.log"

class CustomJsonFormatter(jsonlogger.JsonFormatter):
    def add_fields(self, log_record, record, message_dict):
        super(CustomJsonFormatter, self).add_fields(log_record, record, message_dict)
        # Добавляем дополнительные поля для Loki
        if not log_record.get('timestamp'):
            log_record['timestamp'] = record.created
        if not log_record.get('level'):
            log_record['level'] = record.levelname
        if not log_record.get('module'):
            log_record['module'] = record.module
        if not log_record.get('function'):
            log_record['function'] = record.funcName

class CorrelationFilter(logging.Filter):
    def filter(self, record):
        if not hasattr(record, 'correlation_id'):
            record.correlation_id = None
        if not hasattr(record, 'tx_id'):
            record.tx_id = None
        return True

# Создаем логгер
logger = logging.getLogger('fraud_service')
logger.setLevel(logging.INFO)

# Создаем форматтер для JSON логов
formatter = CustomJsonFormatter(
    '%(timestamp)s %(level)s %(module)s %(function)s %(message)s '
    '%(correlation_id)s %(tx_id)s %(pathname)s %(lineno)d'
)

# Настраиваем файловый handler с ротацией
file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=10*1024*1024,  # 10MB
    backupCount=5,
    encoding='utf-8'
)
file_handler.setFormatter(formatter)
file_handler.setLevel(logging.INFO)

# Настраиваем консольный handler для отладки
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
console_handler.setLevel(logging.INFO)

# Добавляем handlers и фильтр к логгеру
logger.addHandler(file_handler)
logger.addHandler(console_handler)
logger.addFilter(CorrelationFilter())
logger.propagate = False

# Добавляем информацию о старте сервиса
logger.info(
    "Logging system initialized", 
    extra={
        "log_file": str(LOG_FILE),
        "log_level": "INFO",
        "handlers": ["file", "console"]
    }
)

# Подключаем access-логи Uvicorn к нашему файловому JSON-логеру,
# чтобы Promtail (job=app) тоже их собирал в Loki
try:
    uvicorn_access_logger = logging.getLogger("uvicorn.access")
    # Избежим дублирования одинаковых handler-ов
    has_file = any(isinstance(h, RotatingFileHandler) and getattr(h, 'baseFilename', None) == str(LOG_FILE) for h in uvicorn_access_logger.handlers)
    if not has_file:
        uvicorn_access_logger.addHandler(file_handler)
    uvicorn_access_logger.setLevel(logging.INFO)
except Exception:
    pass