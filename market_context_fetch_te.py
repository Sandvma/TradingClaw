import json
import os
from dataclasses import dataclass
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

import requests

TZ_CR = ZoneInfo("America/Costa_Rica")


def _impact_from_event(ev: dict) -> str:
    # TradingEconomics API may expose fields like "Importance" (0-3) or "Importance" text.
    imp = ev.get("Importance")
    if imp is None:
        imp = ev.get("importance")
    if isinstance(imp, (int, float)):
        return "high" if int(imp) >= 3 else ("medium" if int(imp) == 2 else "low")
    if isinstance(imp, str):
        s = imp.strip().lower()
        if "high" in s:
            return "high"
        if "medium" in s:
            return "medium"
        if "low" in s:
            return "low"
    # Fallback heuristic: treat central-bank decisions / CPI / NFP as high
    title = (ev.get("Event") or ev.get("event") or "").upper()
    for kw in ("FOMC", "FED", "CPI", "INFLATION", "NON FARM", "NFP", "INTEREST RATE", "RATE DECISION", "POWELL"):
        if kw in title:
            return "high"
    return "medium"


def _ccy_from_country(country: str) -> str:
    # Minimal mapping for our universe
    c = (country or "").strip().lower()
    if "united states" in c or c == "u.s." or c == "us":
        return "USD"
    if "japan" in c:
        return "JPY"
    if "euro" in c or "european" in c or "germany" in c or "france" in c or "italy" in c or "spain" in c:
        return "EUR"
    if "united kingdom" in c or c == "uk" or "britain" in c:
        return "GBP"
    if "switzerland" in c:
        return "CHF"
    if "australia" in c:
        return "AUD"
    if "canada" in c:
        return "CAD"
    return ""


def _hhmm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def add_minutes(hhmm: str, minutes: int) -> str:
    hh, mm = hhmm.split(":")
    base = datetime(2000, 1, 1, int(hh), int(mm), tzinfo=TZ_CR)
    out = base + timedelta(minutes=minutes)
    return out.strftime("%H:%M")


def fetch_events_for_date(day: date) -> list[dict]:
    # Use guest credentials (public demo). In production you can replace with a paid key.
    # Endpoint: calendar by country range.
    d1 = day.isoformat()
    d2 = day.isoformat()
    url = f"https://api.tradingeconomics.com/calendar/country/all/{d1}/{d2}?c=guest:guest&format=json"
    r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    data = r.json()
    # Filter to exact requested date (API sometimes returns different range depending on access)
    out = []
    for ev in data if isinstance(data, list) else []:
        ds = (ev.get("Date") or "")
        if not ds:
            continue
        try:
            # Date like 2025-08-04T12:30:00
            dt = datetime.fromisoformat(ds)
            # Assume API timestamps are UTC when naive
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=ZoneInfo("UTC"))
            dt_cr = dt.astimezone(TZ_CR)
        except Exception:
            continue
        if dt_cr.date() != day:
            continue

        country = ev.get("Country") or ""
        ccy = _ccy_from_country(country)
        impact = _impact_from_event(ev)
        title = ev.get("Event") or ev.get("event") or ev.get("Category") or ""
        out.append({
            "time": _hhmm(dt_cr),
            "ccy": ccy,
            "impact": impact,
            "title": title,
            "country": country,
            "raw": {"CalendarId": ev.get("CalendarId"), "url": ev.get("URL")},
        })
    return out


def build_market_context(day: date) -> dict:
    events = fetch_events_for_date(day)

    # Universe currencies (expand as your trading universe expands)
    ALLOW_CCYS = ("USD", "EUR", "JPY", "GBP", "CAD", "AUD", "NZD", "CHF")

    def _windows_for_impact(t: str, impact: str) -> dict:
        impact = (impact or "").lower().strip()
        if impact == "high":
            block_start = add_minutes(t, -15)
            block_end = add_minutes(t, 30)
            sensitive_end = add_minutes(block_end, 60)
            return {
                "block": [block_start, block_end],
                "sensitive": [block_end, sensitive_end],
            }
        if impact == "medium":
            return {"soft": [add_minutes(t, -10), add_minutes(t, 15)]}
        return {"soft": [add_minutes(t, -5), add_minutes(t, 10)]}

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
        "ts": datetime.now(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z"),
        "source": "tradingeconomics_api_guest",
        "tz": "America/Costa_Rica",
        "date": day.isoformat(),
        "events": filtered,
    }


if __name__ == "__main__":
    obj = build_market_context(date.today())
    print(json.dumps(obj, ensure_ascii=False, indent=2))
