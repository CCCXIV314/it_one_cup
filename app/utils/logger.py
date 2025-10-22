import logging
from pythonjsonlogger import jsonlogger
from app.core.config import settings

class CorrelationFilter(logging.Filter):
    def filter(self, record):
        if not hasattr(record, 'correlation_id'):
            record.correlation_id = None
        return True

# Используйте GELFUDPHandler из graypy
# handler = GELFTCPHandler(
#     host=settings.GRAYLOG_HOST,
#     port=settings.GRAYLOG_PORT,
#     debugging_fields=True  # Опционально: без отладочных полей в проде
# )

# handler.setFormatter(jsonlogger.JsonFormatter(
#     '%(asctime)s %(levelname)s %(message)s %(module)s %(funcName)s %(correlation_id)s'
# ))

logger = logging.getLogger('fraud_service')
logger.setLevel(logging.INFO)
# logger.addHandler(handler)
logger.addFilter(CorrelationFilter())
logger.propagate = False