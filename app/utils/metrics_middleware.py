import time
from typing import Callable
from starlette.requests import Request
from starlette.responses import Response
from prometheus_client import Histogram

HTTP_REQUEST_TIME = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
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
        # Do not create too many unique label values: you may want to normalize path (e.g., remove IDs).
        HTTP_REQUEST_TIME.labels(method=method, path=path, status=status_code).observe(elapsed)
    except Exception:
        # metrics should never break request path
        pass
    return response
