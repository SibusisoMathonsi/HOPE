const notice = document.querySelector("#notice");
let stepSequence = 0;
let hasCandles = false;

function showNotice(message, kind = "success") {
  notice.textContent = message;
  notice.dataset.kind = kind;
  notice.hidden = false;
}

function formatMoney(value) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "$—";
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(amount);
}

function formatAccountMoney(value, currency) {
  const amount = Number(value);
  if (!Number.isFinite(amount) || !currency) return "Unavailable";
  return `${formatQuantity(amount, 2)} ${currency}`;
}

function formatQuantity(value, digits = 8) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat(undefined, {
    maximumFractionDigits: digits,
  }).format(amount);
}

function formatPercent(value) {
  const amount = Number(value);
  return Number.isFinite(amount) ? `${(amount * 100).toFixed(2)}%` : "—%";
}

function formatTimestamp(value) {
  if (!value) return "Not available";
  const timestamp = new Date(value);
  return Number.isNaN(timestamp.getTime()) ? value : timestamp.toLocaleString();
}

async function request(path, options = {}) {
  const response = await fetch(path, options);
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : null;
  if (!response.ok) {
    const detail = payload?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg).join("; ")
      : detail || `Request failed (${response.status})`;
    const error = new Error(message);
    error.requestId = response.headers.get("x-request-id");
    throw error;
  }
  return payload;
}

function reportError(error) {
  const requestId = error.requestId ? ` (request ${error.requestId})` : "";
  showNotice(`${error.message}${requestId}`, "error");
}

function setRows(target, rows, columns, emptyMessage) {
  target.replaceChildren();
  if (!rows.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = columns;
    cell.className = "empty-cell";
    cell.textContent = emptyMessage;
    row.append(cell);
    target.append(row);
    return;
  }
  for (const values of rows) {
    const row = document.createElement("tr");
    for (const value of values) {
      const cell = document.createElement("td");
      if (value && typeof value === "object") {
        cell.textContent = value.text;
        if (value.className) cell.className = value.className;
      } else {
        cell.textContent = value;
      }
      row.append(cell);
    }
    target.append(row);
  }
}

function renderChart(candles) {
  const container = document.querySelector("#price-chart");
  container.replaceChildren();
  if (!candles.length) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "Waiting for automatic MT5 candle sync.";
    container.append(empty);
    return;
  }
  const points = candles.slice(-250);
  const width = 800;
  const height = 220;
  const padding = 18;
  const closes = points.map((candle) => Number(candle.close));
  const min = Math.min(...closes);
  const max = Math.max(...closes);
  const range = max - min || 1;
  const coordinatePairs = closes.map((close, index) => {
    const x =
      padding +
      (index / Math.max(1, closes.length - 1)) * (width - 2 * padding);
    const y =
      height - padding - ((close - min) / range) * (height - 2 * padding);
    return { x, y };
  });
  const coordinateStrings = coordinatePairs.map(
    ({ x, y }) => `${x.toFixed(1)},${y.toFixed(1)}`,
  );
  const coordinates = coordinateStrings.join(" ");
  const linePath = coordinateStrings.join(" L");
  const firstPoint = coordinatePairs[0];
  const lastPoint = coordinatePairs[coordinatePairs.length - 1];
  const areaPath = [
    `M${firstPoint.x.toFixed(1)},${height - padding}`,
    `L${linePath}`,
    `L${lastPoint.x.toFixed(1)},${height - padding} Z`,
  ].join(" ");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `BTC-USD close price history with ${points.length} candles`);
  const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
  title.textContent = `BTC-USD close: ${formatQuantity(min, 2)} to ${formatQuantity(max, 2)}`;
  const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
  const gradient = document.createElementNS("http://www.w3.org/2000/svg", "linearGradient");
  gradient.setAttribute("id", "chart-fill");
  gradient.setAttribute("x1", "0");
  gradient.setAttribute("x2", "0");
  gradient.setAttribute("y1", "0");
  gradient.setAttribute("y2", "1");
  const gradientTop = document.createElementNS("http://www.w3.org/2000/svg", "stop");
  gradientTop.setAttribute("offset", "0%");
  gradientTop.setAttribute("stop-color", "#58e2b4");
  gradientTop.setAttribute("stop-opacity", "0.28");
  const gradientBottom = document.createElementNS("http://www.w3.org/2000/svg", "stop");
  gradientBottom.setAttribute("offset", "100%");
  gradientBottom.setAttribute("stop-color", "#58e2b4");
  gradientBottom.setAttribute("stop-opacity", "0");
  gradient.append(gradientTop, gradientBottom);
  defs.append(gradient);
  const gridLines = Array.from({ length: 5 }, (_, index) => {
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    const y = padding + (index / 4) * (height - padding * 2);
    line.setAttribute("x1", String(padding));
    line.setAttribute("x2", String(width - padding));
    line.setAttribute("y1", y.toFixed(1));
    line.setAttribute("y2", y.toFixed(1));
    line.setAttribute("class", "chart-grid-line");
    return line;
  });
  const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
  area.setAttribute("d", areaPath);
  area.setAttribute("class", "chart-area");
  const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  line.setAttribute("points", coordinates);
  line.setAttribute("class", "chart-line");
  const latestRing = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  latestRing.setAttribute("cx", lastPoint.x.toFixed(1));
  latestRing.setAttribute("cy", lastPoint.y.toFixed(1));
  latestRing.setAttribute("r", "8");
  latestRing.setAttribute("class", "chart-latest-ring");
  const latestPoint = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  latestPoint.setAttribute("cx", lastPoint.x.toFixed(1));
  latestPoint.setAttribute("cy", lastPoint.y.toFixed(1));
  latestPoint.setAttribute("r", "3.5");
  latestPoint.setAttribute("class", "chart-latest-point");
  svg.append(title, defs, ...gridLines, area, line, latestRing, latestPoint);
  container.append(svg);
}

function renderSession(session) {
  const status = document.querySelector("#session-status");
  status.textContent = session.status;
  status.dataset.status = session.status;
  document.querySelector("#session-id").textContent = `Session ${session.id}`;
  document.querySelector("#start-session").disabled =
    session.status === "running" || session.status === "halted" || !hasCandles;
  document.querySelector("#pause-session").disabled = session.status !== "running";
  document.querySelector("#step-session").disabled = session.status !== "running";
  document.querySelector("#new-session").disabled = session.status === "running";
}

function renderMT5Account(account) {
  const state = document.querySelector("#mt5-account-state");
  const message = document.querySelector("#mt5-account-message");
  const fields = [
    "#mt5-account-balance",
    "#mt5-account-equity",
    "#mt5-account-free-margin",
    "#mt5-account-profit",
    "#mt5-account-currency",
    "#mt5-account-margin",
    "#mt5-account-margin-level",
  ];
  state.textContent = account.state;
  state.dataset.status = account.state;

  if (account.state !== "connected") {
    message.textContent = `MT5 account data unavailable: ${account.error || "terminal is not connected"}`;
    for (const selector of fields) {
      document.querySelector(selector).textContent = "Unavailable";
    }
    setRows(
      document.querySelector("#mt5-positions-table"),
      [],
      6,
      "Positions unavailable while MT5 account data is disconnected.",
    );
    return;
  }

  message.textContent = `Read-only snapshot · Updated ${formatTimestamp(account.last_updated_at)}.`;
  document.querySelector("#mt5-account-balance").textContent =
    formatAccountMoney(account.balance, account.currency);
  document.querySelector("#mt5-account-equity").textContent =
    formatAccountMoney(account.equity, account.currency);
  document.querySelector("#mt5-account-free-margin").textContent =
    formatAccountMoney(account.free_margin, account.currency);
  document.querySelector("#mt5-account-profit").textContent =
    formatAccountMoney(account.profit, account.currency);
  document.querySelector("#mt5-account-currency").textContent = account.currency;
  document.querySelector("#mt5-account-margin").textContent =
    formatAccountMoney(account.margin, account.currency);
  document.querySelector("#mt5-account-margin-level").textContent =
    account.margin_level === null || Number(account.margin_level) <= 0
      ? "Not applicable"
      : `${formatQuantity(account.margin_level, 2)}%`;
  setRows(
    document.querySelector("#mt5-positions-table"),
    account.positions.map((position) => [
      position.symbol,
      { text: position.side, className: `side-${position.side}` },
      formatQuantity(position.volume),
      formatQuantity(position.entry_price, 2),
      formatQuantity(position.current_price, 2),
      {
        text: formatAccountMoney(position.profit, account.currency),
        className: Number(position.profit) >= 0 ? "account-profit-positive" : "account-profit-negative",
      },
    ]),
    6,
    `No open ${account.symbol} positions.`,
  );
}

function renderPerformance(performance) {
  document.querySelector("#performance-paper").textContent =
    formatMoney(performance.paper_final_equity);
  document.querySelector("#performance-strategy").textContent =
    formatMoney(performance.backtest_final_equity);
  document.querySelector("#performance-baseline").textContent =
    formatMoney(performance.buy_and_hold_final_equity);
  document.querySelector("#performance-drawdown").textContent =
    formatPercent(performance.backtest_max_drawdown);
  document.querySelector("#performance-observations").textContent =
    String(performance.backtest_observations);
}

function renderMT5Status(sync) {
  const state = document.querySelector("#mt5-sync-state");
  const message = document.querySelector("#mt5-sync-message");
  state.textContent = sync.state;
  state.dataset.status = sync.state;
  document.querySelector("#mt5-latest-candle").textContent =
    formatTimestamp(sync.latest_candle_at);

  if (sync.state === "connected") {
    message.textContent =
      `Last sync ${formatTimestamp(sync.last_success_at)}: ` +
      `${sync.last_imported} new candles, ${sync.last_duplicates} unchanged.`;
  } else if (sync.state === "error") {
    message.textContent = `MT5 sync failed: ${sync.error}. Retrying automatically.`;
  } else if (sync.state === "disabled") {
    message.textContent = "Automatic MT5 sync is disabled in the application configuration.";
  } else {
    message.textContent = "Connecting to MT5 and loading candle data...";
  }
}

function renderAutoSimulationStatus(auto) {
  const status = document.querySelector("#auto-simulation-status");
  status.dataset.state = auto.state;
  if (!auto.enabled) {
    status.textContent = "Automatic paper simulation is disabled in the application configuration.";
  } else if (auto.state === "waiting_for_data") {
    status.textContent = "Waiting for MT5 candles. The paper session will start automatically when data is available.";
  } else if (auto.state === "running") {
    status.textContent = "Automatic paper simulation is processing one candle per minute.";
  } else if (auto.state === "waiting_for_candle") {
    status.textContent = "Caught up with available candles; waiting for the next MT5 candle.";
  } else if (auto.state === "paused") {
    status.textContent = "Automatic processing is paused. Start the session to resume.";
  } else if (auto.state === "halted") {
    status.textContent = "The risk limit halted this session. Review it before creating another session.";
  } else if (auto.state === "error") {
    status.textContent = `Automatic simulation stopped: ${auto.error}. Check the application logs.`;
  } else {
    status.textContent = "Starting automatic paper simulation...";
  }
}

async function refreshDashboard() {
  try {
    const [session, candles, decisions, fills, sessions, mt5Sync, mt5Account, autoSimulation] = await Promise.all([
      request("/api/v1/paper/session"),
      request("/api/v1/market/candles?limit=1000"),
      request("/api/v1/paper/decisions?limit=12"),
      request("/api/v1/paper/fills?limit=12"),
      request("/api/v1/paper/sessions?limit=12"),
      request("/api/v1/market/mt5/status"),
      request("/api/v1/market/mt5/account"),
      request("/api/v1/paper/auto/status"),
    ]);
    renderMT5Status(mt5Sync);
    renderMT5Account(mt5Account);
    renderAutoSimulationStatus(autoSimulation);
    hasCandles = candles.candles.length > 0;
    renderSession(session);
    renderChart(candles.candles);
    const lastCandle = candles.candles[candles.candles.length - 1];
    document.querySelector("#dataset-summary").textContent = hasCandles
      ? `${candles.candles.length} candles · ${lastCandle.interval}`
      : "No candles imported";
    setRows(
      document.querySelector("#decisions-table"),
      decisions.decisions.map((decision) => [
        decision.open_time,
        { text: decision.signal, className: `signal-${decision.signal}` },
        formatPercent(decision.target_exposure),
      ]),
      3,
      "No decisions yet.",
    );
    setRows(
      document.querySelector("#fills-table"),
      fills.fills.map((fill) => [
        fill.open_time,
        { text: fill.side, className: `side-${fill.side}` },
        formatQuantity(fill.quantity),
        formatMoney(fill.fee),
      ]),
      4,
      "No fills yet.",
    );
    setRows(
      document.querySelector("#sessions-table"),
      sessions.sessions.map((item) => [String(item.id), item.status, item.created_at]),
      3,
      "No session history.",
    );
    try {
      renderPerformance(await request("/api/v1/paper/performance"));
    } catch (error) {
      document.querySelector("#performance-observations").textContent = "Unavailable";
      if (hasCandles) reportError(error);
    }
  } catch (error) {
    reportError(error);
  }
}

async function runAction(button, action, successMessage) {
  button.disabled = true;
  try {
    await action();
    await refreshDashboard();
    showNotice(successMessage);
  } catch (error) {
    reportError(error);
    await refreshDashboard();
  }
}

document.querySelector("#refresh-dashboard").addEventListener("click", refreshDashboard);
document.querySelector("#start-session").addEventListener("click", (event) => {
  runAction(event.currentTarget, () => request("/api/v1/paper/session/start", { method: "POST" }), "Simulation started.");
});
document.querySelector("#pause-session").addEventListener("click", (event) => {
  runAction(event.currentTarget, () => request("/api/v1/paper/session/pause", { method: "POST" }), "Simulation paused.");
});
document.querySelector("#new-session").addEventListener("click", (event) => {
  runAction(event.currentTarget, () => request("/api/v1/paper/session/new", { method: "POST" }), "New paper session created.");
});
document.querySelector("#step-session").addEventListener("click", (event) => {
  stepSequence += 1;
  const key = globalThis.crypto?.randomUUID
    ? globalThis.crypto.randomUUID()
    : `${Date.now()}-${stepSequence}`;
  runAction(
    event.currentTarget,
    () => request("/api/v1/paper/session/step", {
      method: "POST",
      headers: { "Idempotency-Key": key },
    }),
    "Processed the next candle.",
  );
});
refreshDashboard();
window.setInterval(refreshDashboard, 30000);

const topbar = document.querySelector(".topbar");
let lastScrollY = window.scrollY;
let scrollFrame = 0;
const sectionLinks = [...document.querySelectorAll(".topbar-nav a")];
if ("IntersectionObserver" in globalThis && sectionLinks.length) {
  const sectionObserver = new IntersectionObserver(
    (entries) => {
      const current = entries
        .filter((entry) => entry.isIntersecting)
        .sort((left, right) => right.intersectionRatio - left.intersectionRatio)[0];
      if (!current) return;
      for (const link of sectionLinks) {
        const active = link.hash === `#${current.target.id}`;
        link.classList.toggle("nav-link-active", active);
        if (active) {
          link.setAttribute("aria-current", "location");
        } else {
          link.removeAttribute("aria-current");
        }
      }
    },
    { rootMargin: "-18% 0px -68% 0px", threshold: [0, 0.15, 0.35, 0.6] },
  );
  for (const link of sectionLinks) {
    const section = document.querySelector(link.hash);
    if (section) sectionObserver.observe(section);
  }
}

window.addEventListener(
  "scroll",
  () => {
    if (scrollFrame) return;
    scrollFrame = window.requestAnimationFrame(() => {
      const currentScrollY = window.scrollY;
      if (currentScrollY < 72 || currentScrollY < lastScrollY - 5) {
        topbar.classList.remove("is-hidden");
      } else if (currentScrollY > lastScrollY + 8) {
        topbar.classList.add("is-hidden");
      }
      lastScrollY = currentScrollY;
      scrollFrame = 0;
    });
  },
  { passive: true },
);
