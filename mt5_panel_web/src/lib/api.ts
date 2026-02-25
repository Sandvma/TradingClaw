export type Health = { ok: boolean; ts: string };
export type BridgeStatus = any;
export type PositionsResp = { ts: string; count: number; positions: any[] };
export type TfPanel = {
  ts: string;
  window_minutes: number;
  tf_blocks: number;
  tf_errors: number;
  order_sent: number;
  top_blocked_symbols: [string, number][];
  top_blocked_strategies: [string, number][];
  top_must_failed: [string, number][];
};
export type RecentEvents = { ts: string; events: any[] };

const LS_KEY = "btp_api_base";

export function defaultApiBase(): string {
  return import.meta.env.VITE_API_BASE_URL || "http://100.124.254.69:8788";
}

export function getApiBase(): string {
  return localStorage.getItem(LS_KEY) || defaultApiBase();
}

export function setApiBase(url: string) {
  localStorage.setItem(LS_KEY, url.replace(/\/+$/, ""));
}

async function getJson<T>(path: string): Promise<T> {
  const base = getApiBase().replace(/\/+$/, "");
  const res = await fetch(`${base}${path}`);
  if (!res.ok) {
    const txt = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText} ${txt}`);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => getJson<Health>("/health"),
  bridgeStatus: () => getJson<BridgeStatus>("/bridge/status"),
  positions: () => getJson<PositionsResp>("/positions"),
  tfPanel: (minutes = 60) => getJson<TfPanel>(`/tf/panel?minutes=${minutes}`),
  recentEvents: (limit = 200) => getJson<RecentEvents>(`/events/recent?limit=${limit}`),
  wsEventsUrl: () => {
    const base = getApiBase().replace(/\/+$/, "");
    // Convert http(s) -> ws(s)
    const u = new URL(base);
    const wsProto = u.protocol === "https:" ? "wss:" : "ws:";
    return `${wsProto}//${u.host}/ws/events`;
  },
};
