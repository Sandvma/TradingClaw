import { useEffect, useMemo, useRef, useState } from "react";
import "./App.css";
import { api, getApiBase, setApiBase } from "./lib/api";

type Tab = "dashboard" | "live" | "settings";

function kvList(title: string, items: [string, number][]) {
  return (
    <div className="card">
      <h3>{title}</h3>
      {items.length === 0 ? (
        <div className="muted">(sin datos)</div>
      ) : (
        <ul>
          {items.map(([k, v]) => (
            <li key={k}>
              <b>{k}</b>: {v}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState<Tab>("dashboard");
  const [apiBase, setApiBaseState] = useState(getApiBase());

  const [health, setHealth] = useState<any>(null);
  const [bridge, setBridge] = useState<any>(null);
  const [tf, setTf] = useState<any>(null);
  const [positions, setPositions] = useState<any>(null);
  const [err, setErr] = useState<string>("");

  // live feed
  const [live, setLive] = useState<any[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const [liveOn, setLiveOn] = useState(true);

  const wsUrl = useMemo(() => api.wsEventsUrl(), [apiBase]);

  async function refresh() {
    setErr("");
    try {
      const [h, b, t, p] = await Promise.all([
        api.health(),
        api.bridgeStatus(),
        api.tfPanel(60),
        api.positions(),
      ]);
      setHealth(h);
      setBridge(b);
      setTf(t);
      setPositions(p);
    } catch (e: any) {
      setErr(String(e?.message || e));
    }
  }

  useEffect(() => {
    refresh();
    const id = window.setInterval(refresh, 10_000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiBase]);

  useEffect(() => {
    // websocket live feed
    if (!liveOn) return;

    try {
      wsRef.current?.close();
    } catch {}

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onmessage = (ev) => {
      try {
        const o = JSON.parse(ev.data);
        if (o?.kind === "heartbeat") return;
        setLive((prev) => [o, ...prev].slice(0, 300));
      } catch {
        // ignore
      }
    };

    ws.onerror = () => {
      // allow reconnect via periodic refresh / toggle
    };

    return () => {
      try {
        ws.close();
      } catch {}
    };
  }, [wsUrl, liveOn]);

  function saveSettings() {
    setApiBase(apiBase);
    setApiBaseState(getApiBase());
    refresh();
  }

  const equity = bridge?.account?.equity;
  const balance = bridge?.account?.balance;
  const dailyPnl = bridge?.state?.daily_pnl;
  const tradesToday = bridge?.state?.trades_today;
  const armed = bridge?.state?.armed;
  const kill = bridge?.state?.kill_switch;

  return (
    <div className="container">
      <header>
        <div>
          <h1>Bill Trader Panel</h1>
          <div className="muted">API: {apiBase}</div>
        </div>
        <nav>
          <button className={tab === "dashboard" ? "active" : ""} onClick={() => setTab("dashboard")}>
            Dashboard
          </button>
          <button className={tab === "live" ? "active" : ""} onClick={() => setTab("live")}>
            Live
          </button>
          <button className={tab === "settings" ? "active" : ""} onClick={() => setTab("settings")}>
            Settings
          </button>
        </nav>
      </header>

      {err ? (
        <div className="error">
          <b>Error:</b> {err}
          <div className="muted" style={{ marginTop: 8 }}>
            Tip: prueba en el teléfono <code>{apiBase}/health</code>
          </div>
        </div>
      ) : null}

      {tab === "dashboard" ? (
        <>
          <div className="grid">
            <div className="card">
              <h3>Estado</h3>
              <div>Health: {health?.ok ? "OK" : "—"}</div>
              <div>armed: {String(armed)}</div>
              <div>kill_switch: {String(kill)}</div>
              <div>trades_today: {tradesToday ?? "—"}</div>
            </div>

            <div className="card">
              <h3>Cuenta</h3>
              <div>equity: {equity ?? "—"}</div>
              <div>balance: {balance ?? "—"}</div>
              <div>daily_pnl: {dailyPnl ?? "—"}</div>
            </div>

            <div className="card">
              <h3>Posiciones</h3>
              <div>count: {positions?.count ?? "—"}</div>
              <div className="muted">(tabla detallada en v1.1)</div>
            </div>
          </div>

          <div className="grid">
            <div className="card">
              <h3>TF (60m)</h3>
              <div>blocks: {tf?.tf_blocks ?? "—"}</div>
              <div>errors: {tf?.tf_errors ?? "—"}</div>
              <div>order_sent: {tf?.order_sent ?? "—"}</div>
            </div>
            {kvList("Top symbols blocked", tf?.top_blocked_symbols || [])}
            {kvList("Top strategies blocked", tf?.top_blocked_strategies || [])}
            {kvList("Top must_failed", tf?.top_must_failed || [])}
          </div>

          <div className="row">
            <button onClick={refresh}>Refresh</button>
          </div>

          <div className="card">
            <h3>Nota</h3>
            <div className="muted">
              Esto es el esqueleto del PWA. En la siguiente iteración metemos los gráficos (equity + P&L diario) y una tabla de posiciones.
            </div>
          </div>
        </>
      ) : null}

      {tab === "live" ? (
        <>
          <div className="row">
            <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input type="checkbox" checked={liveOn} onChange={(e) => setLiveOn(e.target.checked)} />
              Live WS
            </label>
            <div className="muted">WS: {wsUrl}</div>
          </div>
          <div className="card">
            <h3>Live Feed (últimos {live.length})</h3>
            <div className="feed">
              {live.map((e, idx) => (
                <pre key={idx}>{JSON.stringify(e, null, 2)}</pre>
              ))}
            </div>
          </div>
        </>
      ) : null}

      {tab === "settings" ? (
        <div className="card">
          <h3>Settings</h3>
          <div className="row">
            <label>Server URL</label>
            <input
              style={{ width: "100%" }}
              value={apiBase}
              onChange={(e) => setApiBaseState(e.target.value)}
              placeholder="http://100.124.254.69:8788"
            />
          </div>
          <div className="row">
            <button onClick={saveSettings}>Save</button>
            <button
              onClick={async () => {
                try {
                  setApiBase(apiBase);
                  const h = await api.health();
                  alert(`OK: ${h.ts}`);
                } catch (e: any) {
                  alert(`FAIL: ${String(e?.message || e)}`);
                }
              }}
            >
              Test
            </button>
          </div>
          <div className="muted">Se guarda en localStorage del navegador.</div>
        </div>
      ) : null}

      <footer className="muted">v0.1 • Read-only • Tailscale-only recomendado</footer>
    </div>
  );
}
