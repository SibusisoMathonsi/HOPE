# BTC Paper-Trading Research Platform

## Status and scope

This blueprint defines a Python-first, local-first application for researching and
paper-trading BTC strategies. The initial release is deliberately **paper-only**:
it optionally reads market candles and a read-only account snapshot from a local
MetaTrader 5 terminal, but has no exchange credentials, private exchange
endpoints, live order routing, or LLM-controlled risk decisions. A future
live-execution service would require a separate design and an explicit safety
review.

The first useful release should let a user load BTC/USD candle data, run a
deterministic baseline strategy against it, inspect decisions and simulated fills,
and compare results with a frozen buy-and-hold baseline. Strategy outputs and
trade outcomes are persisted so later learning components have auditable data.
It must not claim profitability or treat backtest results as evidence of future
returns.

## Design principles

- Python is the primary implementation language. Do not introduce Go, C++, or
  Rust until a measured bottleneck or a separately reviewed execution boundary
  justifies it.
- Keep the first release as one deployable application with clear module
  boundaries; avoid distributed agents, message brokers, vector databases, and
  knowledge graphs until experiments show they add value.
- Use deterministic calculations for signals, sizing, fees, and risk checks.
  Learning or language-model outputs can later inform research, but cannot
  bypass deterministic risk controls.
- Persist decisions, inputs, strategy versions, simulated orders, fills, and
  outcomes so a run can be inspected and reproduced.
- Fail closed: invalid or missing market data must not produce an order.
- Make paper/live mode explicit in configuration and UI; this release supports
  paper mode only.

## Runtime and dependencies

- Python 3.11 or newer.
- FastAPI for HTTP routes, Pydantic for request/response validation, and
  Uvicorn for local serving.
- The pinned MetaTrader 5 Python package as an optional Windows-only dependency
  for read-only access to the already-running local terminal.
- SQLite for the initial durable store, accessed through Python's standard
  `sqlite3` module. Keep database access behind a repository layer so a later
  migration can be evaluated without coupling business logic to SQL.
- Server-rendered HTML templates and static CSS/JavaScript served by FastAPI.
  This avoids a separate frontend build system while keeping the dashboard
  usable in a browser.
- Pytest and FastAPI's test client for unit, API, and end-to-end HTTP workflow
  tests. Browser interactions are also verified against a local app instance.

Dependencies must be pinned in the project manifest. Runtime configuration is
read from environment variables and validated at startup. The app reads
read-only account metrics from MT5 but does not store account identifiers or
terminal credentials.

## Folder structure

```text
.
├── ARCHITECTURE.md
├── README.md
├── pyproject.toml
├── src/
│   └── btc_trader/
│       ├── __init__.py
│       ├── app.py
│       ├── config.py
│       ├── db.py
│       ├── middleware.py
│       ├── domain/
│       │   ├── candles.py
│       │   ├── decisions.py
│       │   ├── numeric.py
│       │   ├── portfolio.py
│       │   └── risk.py
│       ├── repositories/
│       │   ├── candles.py
│       │   ├── events.py
│       │   └── paper_trading.py
│       ├── services/
│       │   ├── accounting.py
│       │   ├── backtest.py
│       │   ├── market_data.py
│       │   ├── mt5_auto_sync.py
│       │   ├── mt5_market_data.py
│   │       ├── paper_auto_run.py
│       │   ├── paper_trading.py
│       │   ├── risk.py
│       │   └── strategy.py
│       ├── api/
│       │   ├── health.py
│       │   ├── market.py
│       │   ├── paper.py
│       │   ├── schemas.py
│       │   └── views.py
│       ├── templates/
│       │   ├── base.html
│       │   └── dashboard.html
│       └── static/
│           ├── app.css
│           └── app.js
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_backtest.py
    │   ├── test_candles.py
    │   ├── test_config.py
    │   ├── test_risk.py
    │   ├── test_strategy.py
    │   └── test_paper_trading.py
    ├── api/
    │   ├── test_market_api.py
    │   ├── test_paper_api.py
    │   └── test_views.py
    └── e2e/
        └── test_paper_workflow.py
```

Tests use isolated temporary SQLite databases and deterministic fixtures. No test
may access a real exchange or require credentials.

## Component responsibilities

### Application and API

- `app.py` creates the FastAPI application, initializes the database, starts
  automatic MT5 candle sync and paper simulation, mounts static files, and
  registers API and browser routes.
- `middleware.py` assigns a request ID, bounds request bodies, and logs request
  completion/errors without logging secrets or full request payloads.
- `config.py` reads the database path and validates initial paper balance, fee
  rate, strategy windows, and risk limits. Unsafe or malformed values cause a
  clear startup error.
- `api/market.py` exposes validated candle import and read operations, including
  read-only MetaTrader 5 candle and account snapshot endpoints.
- `api/paper.py` exposes paper-session controls, one-step simulation, portfolio,
  decisions, fills, and automatic simulation status.
- `api/health.py` reports process and database readiness without exposing
  sensitive configuration.
- `api/views.py` renders the accessible dashboard; user-facing API errors are
  returned with explicit status codes and request IDs.

### Domain and services

- `domain/` contains typed domain values and invariants, independent of HTTP and
  database details.
- `services/market_data.py` validates, orders, and deduplicates OHLCV candles.
  Imports use validated API payloads or the local MT5 candle reader; a public
  exchange feed adapter is a separately tested addition.
- `services/mt5_market_data.py` optionally reads closed BTC candles and
  read-only account metrics/positions from the local MetaTrader 5 terminal; it
  never sends or modifies trading orders.
- `services/mt5_auto_sync.py` backfills startup history, polls MT5 for newly
  closed `BTCUSDm` one-hour candles, and reports connection and import status.
  Repeated candles are safely deduplicated.
- `services/paper_auto_run.py` starts the active paper session when data is
  available and processes one candle per configured interval. It respects
  manual pauses and risk halts; a new session after a halt requires user review.
- `services/strategy.py` computes a transparent moving-average crossover
  baseline. The strategy emits a bounded action (`hold`, `buy`, or `sell`), not
  arbitrary exchange instructions.
- `services/risk.py` validates every proposed simulated action against configured
  cash, position, order-size, and drawdown limits. A rejected action is recorded
  with its reason.
- `services/paper_trading.py` applies accepted actions to the paper portfolio,
  accounts for fees, and records fills and portfolio state transactionally.
- `services/backtest.py` replays candles in timestamp order, never using future
  candles to calculate a decision. It reports fees and drawdown and compares the
  strategy to a frozen buy-and-hold baseline.

### Persistence and audit

Repository modules own SQL access. Service methods use explicit transactions
when a decision, simulated order, fill, portfolio update, and audit event must
remain consistent. SQLite foreign keys and uniqueness constraints enforce
referential integrity and idempotency.

An append-only `audit_events` table records market imports, session controls,
decisions, risk rejections, simulated orders, and fills. Updates or deletions of
audit history are not exposed through the application API. Derived performance
summaries may be recalculated from source records.

### Browser UI and state

The dashboard is server-rendered, with progressive-enhancement JavaScript for
MT5 sync status, automatic data refresh, one-candle simulation controls,
portfolio refresh, recent activity, session history, and a close-price chart.
The server and SQLite database are the source of truth; browser state is
disposable and must not be used for risk decisions. User-provided market values
are inserted as text, not interpreted as HTML.

Component hierarchy:

```text
Dashboard
├── SessionStatus (paper-only mode, running/paused, data coverage)
├── MT5AccountPanel (live balance/equity/margin and BTC positions, read-only)
├── MarketDataPanel (MT5 sync status, latest candle, connection errors)
├── StrategyPanel (baseline name/version and latest signal)
├── Controls (start, pause, simulate next candle)
├── RecentDecisions (signal, target exposure, timestamp)
├── RecentFills (simulated price, quantity, fee)
└── BaselineComparison (strategy vs. buy-and-hold metrics)
```

Actions provide disabled/pending controls, visible success messages, and
request-ID-linked errors. Controls are disabled when required data is absent,
the session is paused, or a risk halt is active.

## Initial SQLite data model

All timestamps are UTC ISO-8601 values. Monetary and quantity values use
decimal-safe representations; calculations must not rely on binary floating
point for accounting.

### `candles`

- `id` primary key
- `symbol`, initially restricted to `BTC-USD`
- `interval`, initially restricted to supported candle intervals
- `open_time` UTC timestamp
- `open`, `high`, `low`, `close`, `volume`
- Unique constraint: (`symbol`, `interval`, `open_time`)
- Checks: all prices are positive; volume is non-negative; high is at least open,
  close, and low; low is at most open and close

Duplicate imports are idempotent only when candle values match. Conflicting
values for the same key are rejected and reported rather than silently replaced.
An import batch is all-or-nothing: validate every row before writing any rows.
Accept only explicitly supported intervals; timestamps with offsets are
normalized to UTC, and naive timestamps are rejected. Persist decimal values as
canonical decimal strings so SQLite's floating-point behavior cannot corrupt
accounting or candle values. One interval is allowed per local dataset, and
candle timestamps must align to the start of that interval.

### `paper_sessions`

- `id` primary key
- `status`: `paused`, `running`, or `halted`
- `initial_cash`, `cash`, `btc_position`
- `max_position_fraction`, `max_order_fraction`, `max_drawdown_fraction`
- `target_exposure`, `fee_rate`, `slippage_rate`, `fast_window`, `slow_window`
- `peak_equity`, `created_at`, `updated_at`
- `strategy_id` and immutable `strategy_version`

Only one active paper session is supported at a time; historical sessions are
preserved. Session configuration—including fee/slippage assumptions, strategy
windows, and risk limits—is stored with the session and does not change on
restart. A risk-halted session cannot be resumed; creating a new session starts
with a fresh paper balance while preserving the halted session and its history.

`application_state` stores the active session ID. It is updated in the same
transaction that creates a new session.

### `application_state`

- `key` primary key
- `value`, including the active paper-session ID

### `decisions`

- `id` primary key
- `session_id` foreign key
- `candle_id` foreign key
- `strategy_id`, `strategy_version`
- `signal`: `hold`, `buy`, or `sell`
- `target_exposure`
- `created_at`
- Unique constraint on (`session_id`, `candle_id`, `strategy_version`) to prevent
  processing the same candle twice for one strategy version

### `paper_orders` and `paper_fills`

`paper_orders` records a validated intent with unique `idempotency_key`,
decision/session references, side, requested quantity, status, and timestamp.
`paper_fills` records the execution candle/price, filled quantity, fee, and
timestamp. Order and fill creation, portfolio updates, and audit writes occur in
one database transaction.

### `portfolio_snapshots`

- `id` primary key
- `session_id` foreign key
- `candle_id` foreign key
- `cash`, `btc_position`, `equity`, `drawdown`
- `created_at`
- Unique constraint on (`session_id`, `candle_id`)

### `step_requests`

- (`session_id`, `idempotency_key`) composite primary key
- `result_json` containing the completed step response
- `created_at`

The step endpoint requires a caller-supplied `Idempotency-Key`. A retry with the
same key returns the original response and does not advance another candle.

### `audit_events`

- `id` primary key
- `event_type`
- `entity_type`, `entity_id`
- `payload_json` containing validated, non-secret event details
- `created_at`

The event payload excludes credentials and arbitrary untrusted prompt text.

## API routes

All JSON endpoints are versioned under `/api/v1`. The dashboard uses automatic
MT5 sync and does not require user-uploaded CSV files. The candle import API
continues to accept bounded JSON rows or CSV for programmatic compatibility;
both use the same validation and all-or-nothing persistence behavior. Request
validation is explicit; invalid input returns a client error with field-level
detail, while unexpected server failures are surfaced with a request ID.

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness and readiness |
| `GET` | `/` | Render the dashboard |
| `GET` | `/api/v1/market/candles` | List candles with bounded time range and limit |
| `GET` | `/api/v1/market/mt5/status` | Read automatic MT5 sync status and latest candle |
| `GET` | `/api/v1/market/mt5/account` | Read current account metrics and BTC-symbol positions; identifiers are omitted |
| `POST` | `/api/v1/market/candles/import` | Validate and import candle rows |
| `GET` | `/api/v1/paper/session` | Read current paper-session state |
| `POST` | `/api/v1/paper/session/start` | Start paper simulation if data and limits are valid |
| `POST` | `/api/v1/paper/session/new` | Create a fresh paused paper session; current session must not be running |
| `POST` | `/api/v1/paper/session/pause` | Pause simulation idempotently |
| `POST` | `/api/v1/paper/session/step` | Process exactly the next unprocessed candle; requires `Idempotency-Key` |
| `GET` | `/api/v1/paper/sessions` | List recent sessions without mutating their history |
| `GET` | `/api/v1/paper/portfolio` | Read cash, position, equity, and drawdown |
| `GET` | `/api/v1/paper/decisions` | List paginated strategy decisions |
| `GET` | `/api/v1/paper/fills` | List paginated simulated fills |
| `GET` | `/api/v1/paper/performance` | Return fee-aware metrics and baseline comparison |

No route accepts exchange API keys, places live orders, or changes immutable
strategy versions. The MT5 account endpoint reads current account values without
persisting account identifiers or positions. Request sizes, pagination, CSV row
count, numeric ranges, timestamps, and symbol/interval values are bounded and
validated.
One interval is allowed per local candle dataset so paper sessions and benchmark
replays cannot silently mix timeframes. The dataset has a configured total-row
limit in addition to the per-import and request-body limits.

## Simulation and accounting rules

- Process candles strictly by increasing timestamp; reject or explicitly report
  gaps and duplicates.
- A decision for candle `t` may use only data available at or before its close.
- A signal from candle `t-1` is filled at candle `t`'s open, with configured
  fee and slippage assumptions. The first candle cannot generate a fill. A
  missing next candle means no fill is fabricated; the decision remains
  unfilled until a subsequent valid candle arrives.
- A buy signal moves toward a configured target exposure; a sell signal targets
  zero exposure. The deterministic risk service caps each order and total
  exposure. Defaults are explicitly labeled paper-simulation settings, not
  investment recommendations.
- Orders are bounded by available cash, configured position/order limits, and
  risk checks. No leverage or short positions in the initial release.
- Apply fees before updating cash and equity. Use decimal arithmetic for all
  balances, quantities, fees, and prices.
- A session halts on a configured risk breach; it does not automatically liquidate
  a position in the initial release.
- A known drawdown breach at the next candle open prevents a new simulated order;
  a breach first observed at the candle close halts subsequent steps.
- Each step is idempotent. Retrying after a timeout cannot create a duplicate
  decision, order, fill, or portfolio snapshot.
- Run one application process against SQLite initially. Concurrent step
  requests are serialized with a database write transaction; multi-process
  deployment is deferred until storage and locking are redesigned and tested.

## Error handling and security boundaries

- Validate all data at ingestion and at domain boundaries; never convert invalid
  data into a successful no-op.
- Decimal inputs are limited to 28 significant digits and bounded exponents so
  hostile numeric strings cannot expand into enormous database strings or
  unbounded arithmetic.
- Use bounded request bodies, CSV row counts, date ranges, and query limits.
- Escape all user-supplied text in rendered HTML. Do not render imported CSV
  content as HTML.
- Bind to localhost by default. Document any non-local deployment separately;
  do not imply that the initial app is hardened for public internet exposure.
- Do not log secrets or full untrusted data payloads. Include request IDs and
  log request method, path, and status.
- Apply a restrictive same-origin content policy and reject cross-origin browser
  requests to state-changing API routes.
- No production exchange credentials, live trading, leverage, autonomous LLM
  execution, or external content ingestion in the initial release. The
  dashboard reads MT5 account values and matching BTC positions but does not
  expose account identifiers or mutate positions.
- Keep risk limits in server-side configuration/domain checks, never in the
  browser or model prompt.

## Test and release strategy

- Unit tests cover candle validation, decimal accounting, strategy behavior,
  risk limits, drawdown halt, idempotency, and transaction rollback.
- API tests cover valid and invalid imports, pagination bounds, session
  transitions, missing data, duplicate steps, and unexpected storage failures.
- Workflow tests cover importing data, starting a paper session, stepping through
  candles, reviewing decisions/fills, and pausing after a risk halt.
- Tests use temporary databases and fixed candle data; no network or credentials
  are required.
- Automatic MT5 sync is disabled for tests unless explicitly enabled with a
  mocked adapter.
- Run formatter, linter, unit/API/workflow tests, and a package build before
  release.
- Promote future components only after a predeclared, out-of-sample comparison
  against the simpler baseline. Memory and agent outputs remain informational
  until separately validated.

## Known limitations and deferred decisions

- This is a research and paper-trading foundation, not a financial product or a
  claim of profitable performance.
- The moving-average strategy is a transparent software baseline, not a claim
  of trading edge.
- Public market-data source, jurisdiction, exact candle intervals, and deployment
  target remain configurable decisions. No exchange integration is assumed.
- LLM agents, semantic memory, knowledge graphs, online learning, PPO gating,
  distributed workers, and live execution are deferred.
- Proposed thresholds such as minimum memory sample counts and target Sharpe or
  drawdown are hypotheses. They require statistical justification and must not
  be treated as guarantees or automatic promotion criteria.
