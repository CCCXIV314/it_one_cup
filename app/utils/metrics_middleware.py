import time
from typing import Callable
from starlette.requests import Request
from starlette.responses import Response
from prometheus_client import Histogram, Counter

HTTP_REQUEST_TIME = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path", "status"]
)

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"]
)

HTTP_REQUESTS_ERRORS_TOTAL = Counter(
    "http_requests_errors_total", 
    "Total HTTP errors (4xx, 5xx)",
    ["method", "path", "status"]
)

async def metrics_middleware(request: Request, call_next: Callable):
    start = time.time()
    response = await call_next(request)
    elapsed = time.time() - start
    try:
        path = request.url.path
        method = request.method
        status_code = str(response.status_code)
        
        # Нормализуем путь для уменьшения количества уникальных меток
        normalized_path = normalize_path(path)
        
        # Записываем время выполнения запроса
        HTTP_REQUEST_TIME.labels(method=method, path=normalized_path, status=status_code).observe(elapsed)
        
        # Считаем общее количество запросов
        HTTP_REQUESTS_TOTAL.labels(method=method, path=normalized_path, status=status_code).inc()
        
        # Считаем ошибки (4xx, 5xx)
        if response.status_code >= 400:
            HTTP_REQUESTS_ERRORS_TOTAL.labels(method=method, path=normalized_path, status=status_code).inc()
            
    except Exception:
        # metrics should never break request path
        pass
    return response


def normalize_path(path: str) -> str:
    """Нормализуем пути для уменьшения количества уникальных меток"""
    # Заменяем ID и другие переменные части на placeholder
    if path.startswith("/api/v1/"):
        parts = path.split("/")
        if len(parts) >= 4:
            # /api/v1/transactions/123 -> /api/v1/transactions/{id}
            if parts[3] in ["transactions", "rules", "notifications"] and len(parts) > 4:
                if parts[4].isdigit() or len(parts[4]) > 10:  # ID или UUID
                    parts[4] = "{id}"
                path = "/".join(parts[:5])  # Обрезаем до первого уровня с ID
    return path
