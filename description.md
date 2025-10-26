# Описание проекта и файловая структура

Ниже — обзор каталогов и файлов проекта с кратким описанием назначения каждого.

## Корень репозитория
- `docker-compose.yml` — оркестрация сервисов (PostgreSQL, Redis, Loki, Promtail, Prometheus, Grafana, приложение).
- `Dockerfile` — образ приложения (FastAPI + зависимости).
- `pyproject.toml` — зависимости Python и конфигурация инструментов (ruff/pytest и т.п.).
- `requirements.in` — исходный список Python-зависимостей (для lock/resolve).
- `description.md` — этот файл: обзор структуры и ролей файлов.

## Каталог `alembic/` — миграции БД
- `env.py` — конфигурация Alembic для запуска миграций.
- `script.py.mako` — шаблон генерируемых миграций.
- `versions/initial_revision.py` — начальная ревизия схемы БД.
- `versions/add_telegram_users.py` — миграция, добавляющая таблицу/столбцы для Telegram-пользователей.

## Каталог `app/` — приложение FastAPI
- `main.py` — точка входа FastAPI: создание приложения, middleware, маршруты, startup-логика.

### `app/api/` — HTTP API-роуты
- `deps.py` — зависимости эндпоинтов (инъекции сессий БД и пр.).
- `export.py` — эндпоинты экспорта логов (CSV/JSON и т.п.).
- `logs.py` — эндпоинты для чтения логов (проксирование в Loki/фильтрация).
- `metrics.py` — эндпоинты для проксирования PromQL-запросов в Prometheus.
- `stream.py` — эндпоинты для работы со стримом/очередью логов.
- `v1/` — пространство версионированных API (эндпоинты уровня v1, напр. транзакции/правила/уведомления).

#### Подробно: API-слой (`app/api/*.py`)

- `deps.py`
	- Экспортирует `get_async_db()` — thin-обёртка над `app.core.database.get_db()` для DI FastAPI.
	- Возвращает `AsyncSession` через `async for` генератор.

- `export.py`
	- Маршрут: `GET /api/export/logs` — экспорт логов из Loki.
	- Параметры:
		- `query` (required) — LogQL.
		- `fmt` (optional, default `csv`) — `csv` или `json`.
	- Реализация:
		- Постранично читает Loki (`limit=500`) и стримит ответ (`StreamingResponse`).
		- CSV: столбцы `[ts, labels, msg]`.
		- JSON: каждая строка — JSON-объект лога.
		- Жёсткий лимит экспортируемых строк: 20 000.

- `logs.py`
	- Маршрут: `GET /api/logs` — чтение логов из Loki c нормализацией ответа.
	- Параметры:
		- `query` (required) — LogQL.
		- `limit` (optional) — по умолчанию `settings.LOGS_DEFAULT_LIMIT`, с верхней границей `settings.LOGS_MAX_LIMIT`.
		- `cursor` (optional) — курсор постраничной выборки (если поддержан LokiClient).
		- `start`, `end` (optional, epoch ms) — ограничение временного окна.
	- Ответ: JSON `{ logs: [...], cursor, meta: { count } }`.
	- Ошибки backend проксируются как HTTP 502.

- `metrics.py`
	- Маршрут: `GET /api/metrics` — проксирование PromQL-запросов в Prometheus.
	- Параметры:
		- `query` (required) — PromQL выражение.
		- `start`, `end`, `step` — при наличии всех трёх выполняется `query_range`, иначе `instant query`.
	- Ответ: прозрачный JSON от Prometheus API (`data`, `status` и т.п.). При ошибке — HTTP 502.

- `stream.py`
	- Маршрут: `GET /api/logs/stream` — SSE-поток логов из Loki (эмуляция «живой ленты»).
	- Параметры: `query` (optional; по умолчанию `{job="app"}`).
	- Реализация: периодический polling Loki с интервалом `settings.SSE_POLL_INTERVAL_MS`, поддержка инкрементального курсора по `ts`.
	- Ответ: `text/event-stream` с событиями формата `data: {json}\n\n`.

#### Подробно: API v1 (`app/api/v1/endpoints/*.py`)

- `admin.py`
	- UI-страницы:
		- `GET /api/v1/admin` и `/api/v1/admin/` — `index.html`.
		- `GET /api/v1/admin/transactions` — `transactions.html`.
		- `GET /api/v1/admin/rules` — `rules.html`.
		- `GET /api/v1/admin/metrics` — `metrics.html`.
	- Экспорт CSV транзакций: `GET /api/v1/admin/export/csv`
		- Параметры: `source` (`db|redis`, default `db`), `limit` (default 10000).
		- `source=db`: постраничное чтение SQL (по `created_at, tx_id`), генерация CSV с шапкой.
		- `source=redis`: чтение из Redis Stream (`XRANGE`), CSV с шапкой даже при пустом стриме.
		- Заголовок ответа `Content-Disposition` формирует имя файла.
		- Поля CSV: `id, correlation_id, status, created_at, processed_at, from_account, to_account, amount, type, merchant_category, location, device_used, ip_address, device_hash`.

- `rules.py`
	- CRUD правил детекции:
		- `POST /api/v1/rules/` — создать правило. Валидация `type/config` через `rules_validator`. Ответ `RuleResponse` (201).
		- `GET /api/v1/rules/` — список правил c `skip/limit`.
		- `GET /api/v1/rules/{rule_id}` — получить правило; 404 если нет.
		- `PUT /api/v1/rules/{rule_id}` — обновить; при наличии `config` — повторная валидация. 404 если нет.
		- `POST /api/v1/rules/{rule_id}/toggle` — включить/выключить (`enabled: bool`).
		- `DELETE /api/v1/rules/{rule_id}` — удаление (в текущей реализации — hard delete, 204/404).

- `transactions.py`
	- Создание батчем: `POST /api/v1/transactions/`
		- Тело: `TransactionBatch` со списком `IncomingTransaction`.
		- Для каждой транзакции: маппинг во внутренний формат, `ingest_transaction` (сохраняет/ставит в очередь), собирает `TransactionResponse`.
		- Ошибки по отдельным элементам не валят весь батч — в ответе для таких элементов `status=error` и `result.error`.
	- Статистика: `GET /api/v1/transactions/stats` — агрегаты по статусам/флагу reviewed (см. `get_status_stats`).
	- Детали: `GET /api/v1/transactions/{tx_id}`
		- Возвращает транзакцию и связанные логи из Loki, отфильтрованные по `correlation_id` (или `tx_id`, если корреляции нет).
		- При обращении помечает транзакцию как `reviewed` (ошибки логируются, но не прерывают ответ).
		- Ответ содержит нормализованные/дедуплицированные логи, отсортированные по времени.
	- Список: `GET /api/v1/transactions/` — фильтр `status?`, пагинация `skip/limit`.

- `webhooks.py`
	- `POST /api/v1/webhooks/alerts` — приём уведомлений из внешних систем (демо).
		- Логирует полезную нагрузку, заголовки, ip клиента; здесь можно расширить обработку.
		- Успех: `{status: "received", message, timestamp}`; ошибки → 400.
	- `GET /api/v1/webhooks/alerts/test` — health-check/test ответ для быстрой проверки интеграции.

### `app/core/` — базовая конфигурация/инфраструктура
- `config.py` — конфигурация приложения (переменные окружения, BASE_URL-ы и лимиты).
- `database.py` — инициализация подключения к БД (SQLAlchemy Async, Session/Engine, Base).

### `app/crud/` — слой доступа к данным (CRUD)
- `notification.py` — CRUD-операции для уведомлений.
- `rule.py` — CRUD-операции для правил.
- `telegram_user.py` — CRUD-операции для Telegram-пользователей.
- `transaction.py` — CRUD-операции для транзакций.

### `app/models/` — SQLAlchemy-модели
- `__init__.py` — пакетный инициализатор моделей.
- `base.py` — базовая декларативная модель (Base) и общие настройки.
- `metric.py` — модель для хранения служебных/пользовательских метрик в БД.
- `notification.py` — модель сущности уведомлений.
- `rule.py` — модель сущности правила.
- `telegram_user.py` — модель сущности Telegram-пользователя.
- `transaction.py` — модель сущности транзакции.

### `app/schemas/` — Pydantic-схемы (валидация/DTO)
- `notification.py` — схемы запросов/ответов для уведомлений.
- `rule.py` — схемы для правил (создание/чтение/обновление).
- `telegram_user.py` — схемы для Telegram-пользователей.
- `transaction.py` — схемы для транзакций (вход/выход).

### `app/services/` — бизнес-логика и интеграции
- `ingestion.py` — приём транзакций: запись в БД, постановка в Redis Stream (XADD + дедуп), TTL/MAXLEN.
- `loki_client.py` — клиент для Loki (лог-агрегатор).
- `notification_service.py` — сервис отправки уведомлений (каналы, статусы, латентность).
- `prom_client.py` — асинхронный клиент Prometheus (query/query_range).
- `reclaim.py` — переочередирование/ре-чередование транзакций (re-enqueue) при сбоях, обработка stuck.
- `rules_engine.py` — движок правил фрод-детекции, кеширование/оценка транзакций.
- `rules_reload.py` — перезагрузка правил по нотификациям (Redis pub/sub) и вызов колбэков.
- `rules_validator.py` — валидация правил (схемы, допустимые конструкции, ошибки).
- `telegram_bot.py` — Telegram-бот: автосоздание пользователей, команды, оповещения, polling.
- `telegram_notifications.py` — отправка уведомлений через Telegram (массовые рассылки/таргетинг).

### `app/static/` — статические ресурсы UI
- `index.html` — главная страница/дашборд.
- `logs.html` — интерфейс просмотра логов.
- `transactions.html` — интерфейс просмотра транзакций/статистики.
- `scripts/` — JS-скрипты фронтенда (включая запросы PromQL и рендер метрик RPS/Errors/P95).
- `styles/` — CSS-стили интерфейса.

### `app/utils/` — утилиты
- `logger.py` — настройка логирования (консоль + файл, json-форматters, уровни).
- `metrics_middleware.py` — Prometheus-middleware: сбор http_requests_total, http_requests_errors_total, http_request_duration_seconds.

### `app/workers/` — фоновые воркеры
- `notification_worker.py` — обработка очереди уведомлений (отправка, метрики, ack).
- `transaction_worker.py` — потребитель Redis Stream для транзакций, запуск правил, ack, reclaim loop.

## Каталог `docker/` — конфигурации мониторинга/логирования
- `loki-config.yaml` — конфигурация Loki (хранилище, приёмники).
- `prometheus.yml` — конфигурация Prometheus (jobs/targets, scrape-интервалы).
- `promtail-config.yaml` — конфигурация Promtail (источники логов и парсинг).

## Каталог `logs/`
- `fraud_service.log.*` — файлы логов приложения (считиваются Promtail и отправляются в Loki).

---

## Взаимодействие компонентов (вкратце)
1. Пользователь/клиент вызывает HTTP API (FastAPI в `app/main.py`).
2. Запрос валидируется схемами (`app/schemas/`), данные сохраняются CRUD-слоем (`app/crud/`) в модели (`app/models/`).
3. Транзакции дополнительно ставятся в очередь Redis Stream (`app/services/ingestion.py`), воркер (`app/workers/transaction_worker.py`) их обрабатывает и запускает правила (`app/services/rules_engine.py`).
4. Результаты/события попадают в уведомления (`app/services/notification_service.py`, `telegram_*`).
5. Метрики собираются middleware (`app/utils/metrics_middleware.py`) и доступны в `/metrics` для Prometheus.
6. Логи пишутся в `./logs`, promtail читает и отправляет в Loki;