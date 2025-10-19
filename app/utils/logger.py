import logging
import graypy
from graypy.handler import GELFUDPHandler
from pythonjsonlogger import jsonlogger
from ..core.config import settings

class CorrelationFilter(logging.Filter):
    def filter(self, record):
        if hasattr(record, 'correlation_id'):
            record['correlation_id'] = record.correlation_id
        return True

# Используйте GELFUDPHandler из graypy
handler = GELFUDPHandler(
    host=settings.GRAYLOG_HOST,
    port=settings.GRAYLOG_PORT,
    debugging_fields=False  # Опционально: без отладочных полей в проде
)
handler.setFormatter(jsonlogger.JsonFormatter(
    '%(asctime)s %(levelname)s %(message)s %(module)s %(funcName)s %(correlation_id)s'
))

logger = logging.getLogger('fraud_service')
logger.setLevel(logging.INFO)
logger.addHandler(handler)
logger.addFilter(CorrelationFilter())