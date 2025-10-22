# services/prom_client.py
import httpx
from typing import Optional, Dict, Any
from app.core.config import settings

class PromClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 10.0):
        self.base = base_url or settings.PROM_BASE_URL
        self._client = httpx.AsyncClient(timeout=timeout)

    async def query(self, promql: str, time: Optional[float] = None) -> Dict[str, Any]:
        params = {"query": promql}
        if time is not None:
            params["time"] = str(time)
        url = f"{self.base}/api/v1/query"
        r = await self._client.get(url, params=params)
        r.raise_for_status()
        return r.json()

    async def query_range(self, promql: str, start: float, end: float, step: float) -> Dict[str, Any]:
        params = {"query": promql, "start": str(start), "end": str(end), "step": str(step)}
        url = f"{self.base}/api/v1/query_range"
        r = await self._client.get(url, params=params)
        r.raise_for_status()
        return r.json()