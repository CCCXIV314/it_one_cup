# services/loki_client.py
import httpx
import time
from typing import Optional, Dict, Any, List
from urllib.parse import urlencode
from app.core.config import settings # LOKI_BASE_URL, LOGS_DEFAULT_LIMIT

def _ns_from_ms(ms: int) -> str:
    # Loki expects ns timestamps for some endpoints; allow ms -> ns if needed
    return str(int(ms) * 1_000_000)

def try_parse_json(s: str):
    try:
        import json
        return json.loads(s)
    except Exception:
        return None

def parse_labels(stream: Dict[str,str]):
    return stream  # identity — stream is a dict of labels

class LokiClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 10.0):
        self.base = base_url or settings.LOKI_BASE_URL
        self._client = httpx.AsyncClient(timeout=timeout)

    async def query_range(self, query: str, start: Optional[int] = None, end: Optional[int] = None,
                          limit: int = settings.LOGS_DEFAULT_LIMIT, direction: str = "BACKWARD", log_format: str = "json",
                          cursor: Optional[str] = None) -> Dict[str, Any]:
        """
        query: LogQL string
        start, end: epoch ms
        limit: int
        direction: BACKWARD | FORWARD
        """
        params = {"query": query, "limit": str(limit), "direction": direction}
        if start:
            # Loki expects nanoseconds
            params["start"] = _ns_from_ms(start)
        if end:
            params["end"] = _ns_from_ms(end)
        # Loki v1/query_range не поддерживает cursor; оставлено для обратной совместимости, но не используется

        url = f"{self.base}/loki/api/v1/query_range"
        r = await self._client.get(url, params=params)
        r.raise_for_status()
        payload = r.json()

        logs: List[Dict[str, Any]] = []
        max_ts_ns: Optional[int] = None
        # Compatible parse for "streams" result
        data = payload.get("data", {})
        for stream in data.get("result", []):
            labels = parse_labels(stream.get("stream", {}))
            for value in stream.get("values", []):
                ts_ns, line = value  # ts as string nanoseconds; line string
                try:
                    ts_ns_int = int(ts_ns)
                    ts_ms = ts_ns_int // 1_000_000
                except Exception:
                    ts_ns_int = int(time.time() * 1_000_000_000)
                    ts_ms = int(time.time() * 1000)
                parsed = try_parse_json(line)
                if max_ts_ns is None or ts_ns_int > max_ts_ns:
                    max_ts_ns = ts_ns_int
                logs.append({
                    "ts": ts_ms,
                    "ts_ns": ts_ns_int,
                    "msg": line,
                    "json": parsed,
                    "labels": labels
                })

        # Вычислим следующий старт в наносекундах (последняя полученная запись + 1 нс)
        next_start_ns = max_ts_ns + 1 if max_ts_ns is not None else None
        return {"logs": logs, "next_start_ns": next_start_ns, "raw": payload}

    async def label_values(self, label: str) -> List[str]:
        url = f"{self.base}/loki/api/v1/label/{label}/values"
        r = await self._client.get(url)
        r.raise_for_status()
        return r.json().get("data", [])