import os
import xml.etree.ElementTree as ET
import urllib.request
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo

TZ_SRC = ZoneInfo("America/New_York")  # ForexFactory feed is typically ET
TZ_CR = ZoneInfo("America/Costa_Rica")

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
CACHE_PATH = os.path.join(os.path.dirname(__file__), "logs", "ff_calendar_thisweek.xml")
CACHE_MAX_AGE_S = 15 * 60


def _parse_date_mmddyyyy(s: str) -> date | None:
    try:
        s = (s or "").strip()
        if not s:
            return None
        return datetime.strptime(s, "%m-%d-%Y").date()
    except Exception:
        return None


def _parse_time_ampm(s: str) -> tuple[int, int] | None:
    s = (s or "").strip().lower()
    if not s or s in ("all day", "tentative"):
        return None
    try:
        # e.g. 6:00am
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
        return h, m
    except Exception:
        return None


def _now_iso_z() -> str:
    return datetime.now(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z")


def add_minutes(hhmm: str, minutes: int) -> str:
    hh, mm = hhmm.split(":")
    base = datetime(2000, 1, 1, int(hh), int(mm), tzinfo=TZ_CR)
    out = base + timedelta(minutes=minutes)
    return out.strftime("%H:%M")


def _read_cache() -> bytes | None:
    try:
        if not os.path.exists(CACHE_PATH):
            return None
        age = (datetime.now(timezone.utc) - datetime.fromtimestamp(os.path.getmtime(CACHE_PATH), tz=timezone.utc)).total_seconds()
        if age <= CACHE_MAX_AGE_S:
            with open(CACHE_PATH, "rb") as f:
                return f.read()
    except Exception:
        return None
    return None


def _write_cache(raw: bytes):
    try:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        with open(CACHE_PATH, "wb") as f:
            f.write(raw)
    except Exception:
        pass


def fetch_events_for_date(day: date) -> list[dict]:
    raw = _read_cache()
    if raw is None:
        req = urllib.request.Request(
            FEED_URL,
            headers={"User-Agent": "Mozilla/5.0", "Accept": "text/xml,application/xml"},
            method="GET",
        )
        try:
            raw = urllib.request.urlopen(req, timeout=20).read()
            _write_cache(raw)
        except Exception:
            # If rate-limited/offline, fall back to any existing cache (even if stale).
            # If no cache exists, return empty list (caller can fall back to other sources).
            try:
                if os.path.exists(CACHE_PATH):
                    with open(CACHE_PATH, "rb") as f:
                        raw = f.read()
                else:
                    return []
            except Exception:
                return []

    # Feed declares windows-1252; ElementTree handles bytes.
    root = ET.fromstring(raw)
    out: list[dict] = []
    for ev in root.findall("event"):
        title = (ev.findtext("title") or "").strip()
        ccy = (ev.findtext("country") or "").strip().upper()
        d0 = _parse_date_mmddyyyy(ev.findtext("date") or "")
        if d0 != day:
            continue
        impact = (ev.findtext("impact") or "").strip().lower()
        t_raw = (ev.findtext("time") or "").strip()
        hm = _parse_time_ampm(t_raw)
        if not hm:
            continue
        # ForexFactory sometimes uses 12:00am placeholders for events with unknown time.
        # Skip those to avoid bogus windows (especially for speeches).
        if t_raw.strip().lower() == "12:00am" and ("speaks" in title.lower() or "speech" in title.lower()):
            continue
        h, m = hm
        # Interpret in source TZ then convert to Costa Rica.
        dt_src = datetime(day.year, day.month, day.day, h, m, tzinfo=TZ_SRC)
        dt_cr = dt_src.astimezone(TZ_CR)
        out.append({
            "time": dt_cr.strftime("%H:%M"),
            "ccy": ccy,
            "impact": "high" if "high" in impact else ("medium" if "medium" in impact else "low"),
            "title": title,
            "raw": {"feed": "forexfactory_xml", "time_raw": t_raw},
        })
    return out


def build_market_context(day: date) -> dict:
    events = fetch_events_for_date(day)

    # Universe currencies (expand as your trading universe expands)
    ALLOW_CCYS = ("USD", "EUR", "JPY", "GBP", "CAD", "AUD", "NZD", "CHF")

    def _windows_for_impact(t: str, impact: str) -> dict:
        """Return trading restriction windows.

        Policy (Sandro): Only apply news blocking for HIGH impact events.
        Medium/low impact should not create any windows (no soft blocks).
        """
        impact = (impact or "").lower().strip()
        if impact == "high":
            block_start = add_minutes(t, -15)
            block_end = add_minutes(t, 30)
            sensitive_end = add_minutes(block_end, 60)
            return {
                "block": [block_start, block_end],
                "sensitive": [block_end, sensitive_end],
            }
        return {}

    filtered = []
    for ev in events:
        if ev.get("ccy") not in ALLOW_CCYS:
            continue
        impact = (ev.get("impact") or "medium")
        t = ev.get("time")
        if not t:
            continue
        ev["impact"] = (impact if impact in ("high", "medium", "low") else "medium")
        ev["windows"] = _windows_for_impact(t, ev["impact"])
        filtered.append(ev)

    return {
        "ts": _now_iso_z(),
        "source": "forexfactory_xml",
        "tz": "America/Costa_Rica",
        "date": day.isoformat(),
        "events": filtered,
    }


if __name__ == "__main__":
    from datetime import date as _date
    import json

    obj = build_market_context(_date.today())
    print(json.dumps(obj, ensure_ascii=False, indent=2))
