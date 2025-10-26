from typing import Dict, Any, List, Optional, Tuple
import json
import ast
import operator
import logging
import os
from datetime import datetime, timedelta
from collections import defaultdict, deque
import joblib
import numpy as np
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
        
        # Оптимизации из предоставленного кода
        self._results_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_size = 10000
        
        # Локальная история для pattern rules (deque для эффективности)
        self._pattern_history: Dict[str, Dict[str, deque]] = defaultdict(lambda: defaultdict(deque))
        self._pattern_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._last_pattern_cleanup: Dict[str, datetime] = {}
        
        # Статистика производительности
        self._performance_stats = {
            "total_processed": 0,
            "total_fraud": 0,
            "cache_hits": 0,
            "start_time": datetime.now()
        }
        
        # ML модели cache
        self._ml_models: Dict[int, Any] = {}
        self._ml_feature_names: Dict[int, List[str]] = {}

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
        Apply cached rules to tx_data with optimizations:
        - Results caching by transaction_id
        - Short-circuit evaluation for high-priority rules
        - Performance statistics
        
        Returns a result dict with keys: alert (bool), alerts: list of reasons, score: float
        """
        # Проверка кэша
        tx_id = tx_data.get("transaction_id") or tx_data.get("id", "unknown")
        cache_key = str(tx_id)
        
        if cache_key in self._results_cache:
            self._performance_stats["cache_hits"] += 1
            return self._results_cache[cache_key]
        
        start_time = datetime.now()
        results = {"alerts": [], "score": 0.0, "alert": False, "ml_probability": None}
        
        # Сортируем по приоритету (меньше = выше приоритет)
        sorted_rules = sorted(
            [r for r in self.rules_cache if r.get("enabled", True)],
            key=lambda x: x.get("priority", 100)
        )
        
        for rule in sorted_rules:
            try:
                reason = await self._execute_rule(rule, tx_data, session)
                if reason:
                    alert_entry = {"rule": rule["name"], "reason": reason}
                    
                    # Для ML правил сохраняем вероятность
                    if rule.get("type") == "ml" and isinstance(reason, dict):
                        prob = reason.get("probability")
                        if prob is not None:
                            results["ml_probability"] = prob
                            alert_entry["ml_probability"] = prob
                        alert_entry["reason"] = reason.get("message", str(reason))
                    
                    results["alerts"].append(alert_entry)
                    results["score"] += float(rule.get("priority", 100))
                    
                    # Короткое замыкание для критичных правил (приоритет <= 10)
                    if rule.get("priority", 100) <= 10:
                        logger.info("Short-circuit: critical rule triggered", extra={"rule": rule["name"]})
                        break
                        
            except Exception as e:
                logger.exception("Rule execution failed", extra={"rule": rule.get("name"), "error": str(e)})
        
        results["alert"] = len(results["alerts"]) > 0 or results["score"] > 50
        results["evaluation_time_ms"] = (datetime.now() - start_time).total_seconds() * 1000
        
        # Обновляем статистику
        self._performance_stats["total_processed"] += 1
        if results["alert"]:
            self._performance_stats["total_fraud"] += 1
        
        # Сохраняем в кэш с ограничением размера
        if len(self._results_cache) < self._cache_size:
            self._results_cache[cache_key] = results
        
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
            # Оптимизированная обработка pattern с локальным deque для эффективности
            # config: {"group_by": "from_account", "window_seconds": 600, "threshold": 5000, "agg": "sum" | "count", 
            #          "amount_threshold": 100}  # для подсчета малых транзакций
            group_by = cfg.get("group_by")
            window = int(cfg.get("window_seconds", 60))
            threshold = float(cfg.get("threshold", 0))
            agg = cfg.get("agg", "sum")
            amount_threshold = cfg.get("amount_threshold")  # опционально для фильтрации малых транзакций
            
            if not group_by:
                return None
            
            member = str(tx_data.get(group_by))
            rule_id = rule['id']
            
            # Периодическая очистка старых транзакций (раз в 30 секунд)
            current_time = datetime.now()
            last_cleanup = self._last_pattern_cleanup.get(rule_id)
            if last_cleanup is None or (current_time - last_cleanup).total_seconds() > 30:
                await self._cleanup_pattern_history(rule_id, window)
                self._last_pattern_cleanup[rule_id] = current_time
            
            # Парсим timestamp
            try:
                ts = tx_data.get("timestamp")
                if isinstance(ts, str):
                    timestamp = datetime.fromisoformat(ts.replace('Z', '+00:00'))
                elif isinstance(ts, datetime):
                    timestamp = ts
                else:
                    timestamp = current_time
            except Exception:
                timestamp = current_time
            
            # Добавляем транзакцию в локальную историю
            amount = float(tx_data.get("amount", 0) or 0)
            tx_record = {
                'timestamp': timestamp,
                'amount': amount,
                'transaction_id': tx_data.get('transaction_id', 'unknown')
            }
            
            self._pattern_history[rule_id][member].append(tx_record)
            
            # Обновляем счетчики в зависимости от агрегации
            if agg == "count":
                # Для count считаем количество транзакций
                if amount_threshold is not None and amount <= amount_threshold:
                    self._pattern_counts[rule_id][member] += 1
                else:
                    self._pattern_counts[rule_id][member] += 1
            elif agg == "sum":
                # Для sum накапливаем сумму
                self._pattern_counts[rule_id][member] = self._pattern_counts[rule_id][member] + amount
            
            # Проверяем условие
            current_value = self._pattern_counts[rule_id][member]
            
            if agg == "count":
                count = len(self._pattern_history[rule_id][member])
                if amount_threshold is not None:
                    # Считаем только малые транзакции
                    count = sum(1 for tx in self._pattern_history[rule_id][member] if tx['amount'] <= amount_threshold)
                if count >= threshold:
                    return f"pattern count {count} >= {threshold} for {member}"
            elif agg == "sum":
                total_sum = sum(tx['amount'] for tx in self._pattern_history[rule_id][member])
                if total_sum >= threshold:
                    return f"pattern sum {total_sum:.2f} >= {threshold} for {member}"
            
            # Fallback на Redis для совместимости (если нужно)
            # key = f"pattern:zset:{rule['id']}"
            # try:
            #     await self.redis.zincrby(key, member, amount)
            #     await self.redis.expire(key, window)
            # except Exception as e:
            #     logger.warning("Redis pattern fallback failed", extra={"err": str(e)})
            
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

        elif rtype == "ml":
            # ML rule execution
            # config: {"model_path": "/path/to/model.pkl", "feature_names_path": "/path/features.pkl", "threshold": 0.5}
            model_path = cfg.get("model_path")
            feature_names_path = cfg.get("feature_names_path")
            threshold = float(cfg.get("threshold", 0.5))
            
            # Разрешаем пути до локальных артефактов по умолчанию
            # Фактическое расположение моделей: app/local_artefact/ml_model.joblib и model_feature_names.joblib
            artefacts_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "local_artefact"))
            if not model_path or not os.path.isabs(model_path):
                # Если путь пустой или относительный — резолвим в app/local_artefact
                model_path = os.path.join(artefacts_dir, model_path or "ml_model.joblib")
            if not feature_names_path or not os.path.isabs(feature_names_path):
                feature_names_path = os.path.join(artefacts_dir, feature_names_path or "model_feature_names.joblib")

            if not model_path:
                return None
            
            # Загружаем модель если еще не загружена
            rule_id = rule['id']
            if rule_id not in self._ml_models:
                try:
                    await self._load_ml_model(rule_id, model_path, feature_names_path)
                except Exception as e:
                    logger.error(f"Failed to load ML model for rule {rule_id}: {e}")
                    return None
            
            model = self._ml_models.get(rule_id)
            feature_names = self._ml_feature_names.get(rule_id)
            
            if model is None:
                return None
            
            # Извлекаем признаки
            features = self._extract_ml_features(tx_data, feature_names)
            
            try:
                # Предсказание вероятности
                if hasattr(model, 'predict_proba'):
                    probability = model.predict_proba(features)[0, 1]
                else:
                    prediction = model.predict(features)[0]
                    probability = float(prediction)
                
                if probability >= threshold:
                    return {
                        "message": f"ML probability {probability:.3f} >= {threshold}",
                        "probability": float(probability),
                        "threshold": threshold
                    }
            except Exception as e:
                logger.error(f"ML prediction failed: {e}")
                return None
        
        else:
            # unknown rule types ignored
            return None

        return None
    
    async def _cleanup_pattern_history(self, rule_id: int, window_seconds: int):
        """Периодическая очистка старых транзакций из pattern history"""
        if rule_id not in self._pattern_history:
            return
        
        time_threshold = datetime.now() - timedelta(seconds=window_seconds)
        members_to_remove = []
        
        for member, transactions in self._pattern_history[rule_id].items():
            # Удаляем старые транзакции с начала deque
            while transactions and transactions[0]['timestamp'] < time_threshold:
                old_tx = transactions.popleft()
                # Обновляем счетчики при удалении
                if member in self._pattern_counts[rule_id]:
                    self._pattern_counts[rule_id][member] = max(0, self._pattern_counts[rule_id][member] - old_tx['amount'])
            
            # Помечаем пустые группы для удаления
            if not transactions:
                members_to_remove.append(member)
        
        # Удаляем пустые группы
        for member in members_to_remove:
            if member in self._pattern_history[rule_id]:
                del self._pattern_history[rule_id][member]
            if member in self._pattern_counts[rule_id]:
                del self._pattern_counts[rule_id][member]
    
    async def _load_ml_model(self, rule_id: int, model_path: str, feature_names_path: Optional[str] = None):
        """Загрузка ML модели и названий признаков"""
        try:
            import joblib
            
            if not os.path.exists(model_path):
                logger.warning(f"ML model not found: {model_path}")
                return
            
            model = joblib.load(model_path)
            self._ml_models[rule_id] = model
            logger.info(f"ML model loaded for rule {rule_id} from {model_path}")
            
            # Загрузка названий признаков
            if feature_names_path and os.path.exists(feature_names_path):
                feature_names = joblib.load(feature_names_path)
                self._ml_feature_names[rule_id] = list(feature_names)
            elif hasattr(model, 'feature_names_in_'):
                self._ml_feature_names[rule_id] = list(model.feature_names_in_)
            elif hasattr(model, 'get_booster'):
                try:
                    self._ml_feature_names[rule_id] = model.get_booster().feature_names
                except Exception:
                    self._ml_feature_names[rule_id] = None
            else:
                self._ml_feature_names[rule_id] = None
                
        except Exception as e:
            logger.error(f"Error loading ML model: {e}")
            raise
    
    def _extract_ml_features(self, tx_data: Dict[str, Any], feature_names: Optional[List[str]] = None) -> 'np.ndarray':
        """Извлечение признаков для ML модели"""
        try:
            import numpy as np
        except ImportError:
            logger.error("numpy not installed, ML rules disabled")
            return np.array([[0.0]])
        
        if feature_names is None:
            # Дефолтный набор признаков
            default_features = [
                'amount', 'velocity_score', 'geo_anomaly_score', 'spending_deviation_score',
                'hour', 'day_of_week', 'month', 'is_weekend', 'is_night_transaction',
                'is_self_transfer', 'amount_per_velocity', 'amount_log', 'deviation_squared'
            ]
            features = [float(tx_data.get(f, 0.0)) for f in default_features]
        else:
            features = []
            for feature_name in feature_names:
                value = tx_data.get(feature_name, 0.0)
                try:
                    features.append(float(value))
                except (TypeError, ValueError):
                    features.append(0.0)
        
        return np.array(features).reshape(1, -1)
    
    def get_performance_stats(self) -> Dict[str, Any]:
        """Получение статистики производительности"""
        stats = self._performance_stats.copy()
        elapsed = (datetime.now() - stats["start_time"]).total_seconds()
        stats["rps"] = stats["total_processed"] / elapsed if elapsed > 0 else 0
        stats["fraud_ratio"] = stats["total_fraud"] / stats["total_processed"] if stats["total_processed"] > 0 else 0
        stats["cache_size"] = len(self._results_cache)
        stats["cache_hit_ratio"] = stats["cache_hits"] / stats["total_processed"] if stats["total_processed"] > 0 else 0
        stats["total_rules"] = len(self.rules_cache)
        stats["active_rules"] = len([r for r in self.rules_cache if r.get("enabled", True)])
        return stats
    
    def clear_cache(self):
        """Очистка кэша результатов"""
        self._results_cache.clear()
        logger.info("Results cache cleared")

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