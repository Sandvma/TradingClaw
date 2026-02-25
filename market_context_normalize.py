import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(__file__)
LOGS = os.path.join(ROOT, "logs")
PATH = os.path.join(LOGS, "market_context.json")
TZ = ZoneInfo("America/Costa_Rica")


def now_iso():
    return datetime.now(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z")


def parse_time_to_hhmm(s: str) -> str | None:
    s = (s or "").strip().lower()
    if not s or s in ("all day", "tentative"):
        return None
    # Accept already-normalized HH:MM
    try:
        if len(s) == 5 and s[2] == ":":
            hh, mm = s.split(":")
            h = int(hh)
            m = int(mm)
            if 0 <= h <= 23 and 0 <= m <= 59:
                return f"{h:02d}:{m:02d}"
    except Exception:
        pass

    # examples: 9:00am, 10:30pm
    try:
        ampm = s[-2:]
        if ampm not in ("am", "pm"):
            return None
        hhmm = s[:-2]
        hh, mm = hhmm.split(":")
        h = int(hh)
        m = int(mm)
        if ampm == "pm" and h != 12:
            h += 12
        if ampm == "am" and h == 12:
            h = 0
        return f"{h:02d}:{m:02d}"
    except Exception:
        return None


def add_minutes(hhmm: str, minutes: int) -> str:
    hh, mm = hhmm.split(":")
    base = datetime(2000, 1, 1, int(hh), int(mm), tzinfo=TZ)
    out = base + timedelta(minutes=minutes)
    return out.strftime("%H:%M")


def normalize(obj: dict) -> dict:
    # If already normalized, pass through only when explicitly marked.
    # (Some sources may include an empty "windows" key; we still want to compute windows.)
    events = obj.get("events") or []
    if isinstance(obj, dict) and obj.get("note") == "normalized":
        return obj

    out_events = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        ccy = (ev.get("currency") or ev.get("ccy") or "").upper().strip()
        impact_raw = (ev.get("impact") or "").lower()
        title = (ev.get("title") or ev.get("event") or "").strip()
        t_raw = ev.get("time")
        t = parse_time_to_hhmm(t_raw)
        if not t:
            continue
        # keep only our universe currencies
        ALLOW_CCYS = ("USD", "EUR", "JPY", "GBP", "CAD", "AUD", "NZD", "CHF")
        if ccy not in ALLOW_CCYS:
            continue
        impact = "high" if "high" in impact_raw else ("medium" if "medium" in impact_raw else "low")

        def _windows_for_impact(t: str, impact: str, title: str) -> dict:
            """Return trading restriction windows.

            Updated policy:
            - HIGH impact: hard block + sensitive cooldown.
            - MEDIUM impact: soft window (no hard block), triggers soft guardrails.
            - LOW impact: normally no windows, EXCEPT selected USD/Fed speaker events
              (can cause whipsaws/spread spikes even if labeled low).
            """
            if impact == "high":
                block_start = add_minutes(t, -15)
                block_end = add_minutes(t, 30)
                sensitive_end = add_minutes(block_end, 60)
                return {
                    "block": [block_start, block_end],
                    "sensitive": [block_end, sensitive_end],
                }

            # Soft windows
            def _soft_window(min_before: int = 5, min_after: int = 10) -> dict:
                return {"soft": [add_minutes(t, -min_before), add_minutes(t, min_after)]}

            if impact == "medium":
                return _soft_window(5, 15)

            if impact == "low":
                ttl = (title or "").lower()
                # Fed speakers: often whipsaw even when labeled low.
                if "fomc member" in ttl or "fed" in ttl or "powell" in ttl:
                    return _soft_window(5, 15)
                # Oil inventory-ish releases (often tagged USD low) can move energy and risk.
                if "api weekly" in ttl or "statistical bulletin" in ttl:
                    return _soft_window(5, 15)

            return {}

        out_events.append({
            "time": t,
            "ccy": ccy,
            "impact": impact,
            "title": title,
            "windows": _windows_for_impact(t, impact, title),
        })

    # dedup by (time,ccy,title)
    seen = set()
    dedup = []
    for ev in out_events:
        k = (ev["time"], ev["ccy"], ev["title"])
        if k in seen:
            continue
        seen.add(k)
        dedup.append(ev)

    out = {
        "ts": obj.get("ts") or now_iso(),
        "source": obj.get("source") or "unknown",
        "tz": obj.get("tz") or "America/Costa_Rica",
        "date": obj.get("date"),
        "events": dedup,
        "note": "normalized",
    }
    # Preserve fetch health metadata if present
    if "fetch_ok" in obj:
        out["fetch_ok"] = obj.get("fetch_ok")
    if "errors" in obj:
        out["errors"] = obj.get("errors")
    return out


def main():
    if not os.path.exists(PATH):
        print("NO_FILE")
        return 1
    with open(PATH, "r", encoding="utf-8") as f:
        obj = json.load(f)
    norm = normalize(obj)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(norm, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PATH)
    print(f"NORMALIZED events={len(norm.get('events') or [])} source={norm.get('source')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
