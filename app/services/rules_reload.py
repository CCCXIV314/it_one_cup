# app/services/rules_reload.py
import asyncio
import json
import logging
import time
from typing import Callable, Awaitable, Any, Optional
from app.utils.logger import logger
import redis.asyncio as redis

# logger = logging.getLogger("rules_reload")


class RulesReloader:
    """
    Подписчик Redis pub/sub для канала "rules:updates".
    - reload_cb должен быть async-функцией вида: async def reload_cb(payload: dict) -> None
    - защищает от параллельных reloads (asyncio.Lock)
    - делает debounce: если приходят частые обновления, реальные перезагрузки выполняются не чаще, чем debounce_seconds
    - реализует простую логику reconnect с экспоненциальным backoff
    """

    def __init__(
        self,
        redis_url: str,
        reload_cb: Callable[[dict], Awaitable[None]],
        channel: str = "rules:updates",
        decode_responses: bool = True,
        debounce_seconds: float = 1.0,
        reconnect_initial: float = 1.0,
        reconnect_max: float = 30.0,
    ):
        self.redis_url = redis_url
        self._reload_cb = reload_cb
        self.channel = channel
        self.decode_responses = decode_responses
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._lock = asyncio.Lock()
        self._last_reload = 0.0
        self._debounce = debounce_seconds
        self._reconnect_initial = reconnect_initial
        self._reconnect_max = reconnect_max
        self._client: Optional[redis.Redis] = None

    async def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._main_loop())
        logger.info("RulesReloader started, channel=%s", self.channel)

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._client:
            try:
                await self._client.close()
            except Exception:
                pass
        logger.info("RulesReloader stopped")

    async def _main_loop(self):
        backoff = self._reconnect_initial
        while self._running:
            try:
                # create redis client
                self._client = redis.from_url(self.redis_url, decode_responses=self.decode_responses)
                pubsub = self._client.pubsub(ignore_subscribe_messages=True)
                await pubsub.subscribe(self.channel)
                logger.info("Subscribed to Redis channel %s", self.channel)
                backoff = self._reconnect_initial  # reset backoff on success

                # listen loop
                while self._running:
                    # get_message with timeout to be cancellable and to detect _running flag
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if not msg:
                        await asyncio.sleep(0.01)
                        continue

                    raw = msg.get("data")
                    payload = None
                    try:
                        # sometimes raw may be bytes if decode_responses=False
                        if isinstance(raw, (bytes, bytearray)):
                            raw = raw.decode("utf-8", errors="ignore")
                        payload = json.loads(raw) if isinstance(raw, (str, bytes, bytearray)) else raw
                    except Exception:
                        # fallback: wrap raw into dict
                        payload = {"raw": raw}

                    # Debounce + ensure only one reload at a time
                    now = time.monotonic()
                    if now - self._last_reload < self._debounce:
                        logger.debug("Debounced rules update (last=%s, now=%s)", self._last_reload, now)
                        # schedule reload after debounce window
                        asyncio.create_task(self._schedule_reload(self._debounce))
                        continue

                    # perform reload
                    asyncio.create_task(self._safe_reload(payload))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.exception("RulesReloader connection/listen error: %s. Reconnecting in %.1fs", e, backoff)
                try:
                    if self._client:
                        await self._client.close()
                except Exception:
                    pass
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, self._reconnect_max)
            finally:
                # loop will retry if _running
                await asyncio.sleep(0.1)

    async def _schedule_reload(self, delay: float):
        await asyncio.sleep(delay)
        # call safe reload with empty payload (or last-known)
        await self._safe_reload({"reason": "debounce_scheduled"})

    async def _safe_reload(self, payload: dict):
        # avoid concurrent reloads
        if self._lock.locked():
            logger.debug("Reload already in progress, skipping this trigger")
            return
        async with self._lock:
            try:
                logger.info("Invoking rules reload callback, payload=%s", payload)
                await self._reload_cb(payload)
                self._last_reload = time.monotonic()
                logger.info("Rules reload finished")
            except Exception:
                logger.exception("Error while reloading rules")