from typing import Dict, Any, List, Optional
import json
import ast
import operator
import logging
from app.core.config import settings
import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncSession
from app.crud.rule import get_rules  # async
from app.utils.logger import logger
from app.services.telegram_notifications import create_telegram_alert

# logger = logging.getLogger("rules_engine")
REDIS = redis.from_url(settings.REDIS_URL, decode_responses=True)

# Safe expression evaluator using ast
class _SafeEval:
    """
    Supports boolean ops (and/or/not), comparisons, arithmetic (+,-,*,/,//,%), names (variables),
    numeric and string constants.
    Disallows function calls, attribute access, subscripts, comprehensions, etc.
    """

    _ops_bin = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    _ops_cmp = {
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
        ast.Lt: operator.lt,
        ast.LtE: operator.le,
        ast.Gt: operator.gt,
        ast.GtE: operator.ge,
    }
    _ops_bool = {
        ast.And: all,
        ast.Or: any,
    }

    def __init__(self, names: Dict[str, Any]):
        self.names = names

    def eval(self, expr: str) -> Any:
        tree = ast.parse(expr, mode="eval")
        return self._eval_node(tree.body)

    def _eval_node(self, node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            # undefined names -> 0 or None; prefer 0 for numeric operations
            return self.names.get(node.id, 0)
        if isinstance(node, ast.BinOp):
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            fn = self._ops_bin.get(type(node.op))
            if fn is None:
                raise ValueError("Unsupported binary operator")
            return fn(left, right)
        if isinstance(node, ast.UnaryOp):
            operand = self._eval_node(node.operand)
            if isinstance(node.op, ast.USub):
                return -operand
            if isinstance(node.op, ast.UAdd):
                return +operand
            if isinstance(node.op, ast.Not):
                return not operand
            raise ValueError("Unsupported unary op")
        if isinstance(node, ast.BoolOp):
            values = [self._eval_node(v) for v in node.values]
            if isinstance(node.op, ast.And):
                return all(values)
            if isinstance(node.op, ast.Or):
                return any(values)
            raise ValueError("Unsupported bool op")
        if isinstance(node, ast.Compare):
            left = self._eval_node(node.left)
            for op, comparator in zip(node.ops, node.comparators):
                right = self._eval_node(comparator)
                fn = self._ops_cmp.get(type(op))
                if fn is None:
                    raise ValueError("Unsupported comparison")
                if not fn(left, right):
                    return False
                left = right
            return True
        # disallow function calls, attributes, subscripts, etc.
        raise ValueError(f"Unsupported expression node: {type(node).__name__}")


class RulesEngine:
    def __init__(self):
        self.rules_cache: List[Dict[str, Any]] = []
        # Redis client (reuse)
        self.redis = REDIS

    async def load_rules(self, db: Optional[AsyncSession] = None):
        """
        Load rules from DB into self.rules_cache.
        If db is provided, use it; otherwise assume external caller will pass session.
        get_rules(db) is async and returns list of Rule ORM objects.
        """
        if db is None:
            raise ValueError("Async DB session required to load rules")
        rows = await get_rules(db, skip=0, limit=1000)
        # normalize to dict with expected fields
        rules = []
        for r in rows:
            cfg = r.config if hasattr(r, "config") else {}
            rules.append(
                {
                    "id": r.id,
                    "name": getattr(r, "name", f"rule-{r.id}"),
                    "type": getattr(r, "type", "threshold"),
                    "priority": getattr(r, "priority", 100),
                    "enabled": getattr(r, "enabled", True),
                    "config": cfg,
                }
            )
        # deterministic order: by priority asc, then id asc
        self.rules_cache = sorted(rules, key=lambda x: (x["priority"], x["id"]))
        logger.info("Rules loaded into cache", extra={"count": len(self.rules_cache)})

    async def reload_rules(self, payload: dict, db: AsyncSession):
        """
        Callback for hot-reload: caller (reloader) should call this with async DB session (or open one).
        """
        await self.load_rules(db)

    async def apply(self, tx_data: Dict[str, Any], session: AsyncSession) -> Dict[str, Any]:
        """
        Apply cached rules to tx_data.
        session provided for potential stateful checks (pattern rules) or for DB lookups.
        Returns a result dict with keys: alert (bool), alerts: list of reasons, score: float
        """
        results = {"alerts": [], "score": 0.0, "alert": False}
        for rule in self.rules_cache:
            if not rule.get("enabled", True):
                continue
            try:
                reason = await self._execute_rule(rule, tx_data, session)
                if reason:
                    results["alerts"].append({"rule": rule["name"], "reason": reason})
                    # score logic: lower priority => higher importance? Use inverse or just priority.
                    results["score"] += float(rule.get("priority", 0))
            except Exception as e:
                logger.exception("Rule execution failed", extra={"rule": rule.get("name"), "error": str(e)})
        results["alert"] = len(results["alerts"]) > 0 or results["score"] > 50
        return results

    async def _execute_rule(self, rule: Dict[str, Any], tx_data: Dict[str, Any], session: AsyncSession) -> Optional[str]:
        rtype = rule.get("type")
        cfg = rule.get("config", {}) or {}
        # Нормализуем config: если пришла строка JSON, распарсим; поддержим синонимы ключей
        if isinstance(cfg, str):
            try:
                cfg = json.loads(cfg)
            except Exception:
                cfg = {}

        if rtype == "threshold":
            # Поддерживаем оба варианта схемы:
            # {"field": "amount", "operator": ">", "threshold": 2000}
            # {"field": "amount", "op": ">", "value": 2000}
            field = cfg.get("field")
            op = cfg.get("operator") or cfg.get("op")
            threshold = cfg.get("threshold") or cfg.get("value")
            value = tx_data.get(field, 0)
            if value is None:
                value = 0
            # Приведём к числу, если возможно
            try:
                threshold = float(threshold) if threshold is not None else None
            except Exception:
                threshold = None
            if self._compare(value, op, threshold):
                return f"{field} {op} {threshold}"

        elif rtype == "pattern":
            # config: {"group_by": "from_account", "window_seconds": 600, "threshold": 5000, "agg": "sum"}
            group_by = cfg.get("group_by")
            window = int(cfg.get("window_seconds", 60))
            threshold = float(cfg.get("threshold", 0))
            agg = cfg.get("agg", "sum")
            if not group_by:
                return None
            member = str(tx_data.get(group_by))
            key = f"pattern:zset:{rule['id']}"
            # increment member score
            amount = float(tx_data.get("amount", 0) or 0)
            # use zincrby to update running sum for this member
            try:
                # redis-py zincrby(name, value, amount)
                await self.redis.zincrby(key, member, amount)
                await self.redis.expire(key, window)
                score = await self.redis.zscore(key, member)
                if score is None:
                    score = 0.0
                score = float(score)
                if agg == "sum" and score >= threshold:
                    return f"pattern sum {score} >= {threshold}"
                if agg == "count":
                    # if using count, we could maintain a separate key or use zscore increments of 1
                    if score >= threshold:
                        return f"pattern count {score} >= {threshold}"
            except Exception as e:
                logger.exception("Redis error in pattern rule", extra={"err": str(e)})
                return None

        elif rtype == "composite":
            # config: {"expression": "(amount > 50000) and (hour >= 22)"}  (use safe evaluator)
            expr = cfg.get("expression")
            if not expr:
                return None
            # prepare context (flat values)
            ctx = {}
            # flatten tx_data keys to variables; also supply common helper fields like hour, minute
            for k, v in tx_data.items():
                # ensure only simple types
                if isinstance(v, (int, float, str, bool)) or v is None:
                    ctx[k] = v
            # add derived fields
            ts = tx_data.get("timestamp")
            if hasattr(ts, "hour"):
                ctx["hour"] = getattr(ts, "hour")
                ctx["minute"] = getattr(ts, "minute", 0)
            # else:
            #     # try parse if string
            #     try:
            #         from dateutil import parser as _parser
            #         if ts:
            #             dt = _parser.parse(ts)
            #             ctx["hour"] = dt.hour
            #             ctx["minute"] = dt.minute
            #     except Exception:
            #         ctx["hour"] = 0
            #         ctx["minute"] = 0
            try:
                ev = _SafeEval(ctx)
                ok = ev.eval(expr)
                if ok:
                    return f"composite matched: {expr}"
            except Exception as e:
                logger.exception("Composite rule eval failed", extra={"expr": expr, "err": str(e)})
                return None

        else:
            # unknown rule types ignored (ML removed)
            return None

        return None

    def _compare(self, a, op, b):
        try:
            if op == ">": return a > b
            if op == ">=": return a >= b
            if op == "<": return a < b
            if op == "<=": return a <= b
            if op in ("=", "=="): return a == b
            if op == "!=": return a != b
        except Exception:
            return False
        return False