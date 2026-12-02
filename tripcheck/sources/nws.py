"""Source 1: US National Weather Service (api.weather.gov). Free, no key.
Gives (a) active alerts that overlap the travel day and (b) the day's forecast."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ..http_util import get
from ..models import Evidence, SourceStatus

BASE = "https://api.weather.gov"

# Severity: 3 = likely to cancel/ground flights, 2 = likely delays, 1 = minor.
# Hand-set rules (explainable). Unknown events fall back to NWS's own severity field.
EVENT_SEVERITY = {
    "Blizzard Warning": 3, "Winter Storm Warning": 3, "Ice Storm Warning": 3,
    "Tornado Warning": 3, "Hurricane Warning": 3, "Tropical Storm Warning": 3,
    "Extreme Wind Warning": 3, "Storm Surge Warning": 3, "Lake Effect Snow Warning": 3,
    "Hurricane Watch": 2, "Tropical Storm Watch": 2, "Tornado Watch": 2,
    "Winter Storm Watch": 2, "Winter Weather Advisory": 2, "Freezing Rain Advisory": 2,
    "Severe Thunderstorm Warning": 2, "Severe Thunderstorm Watch": 2,
    "High Wind Warning": 2, "High Wind Watch": 2, "Dense Fog Advisory": 2,
    "Flash Flood Warning": 2, "Flood Warning": 2, "Snow Squall Warning": 2,
    "Excessive Heat Warning": 2,
    "Wind Advisory": 1, "Heat Advisory": 1, "Special Weather Statement": 1,
    "Flood Advisory": 1, "Lake Effect Snow Advisory": 1, "Air Quality Alert": 1,
    "Dense Smoke Advisory": 1, "Freezing Fog Advisory": 1,
    # Not relevant to flying:
    "Small Craft Advisory": 0, "Beach Hazards Statement": 0, "Rip Current Statement": 0,
    "Red Flag Warning": 0, "Frost Advisory": 0, "Freeze Warning": 0, "Coastal Flood Advisory": 0,
    "Coastal Flood Warning": 1, "Coastal Flood Watch": 1,
}
_NWS_SEV_FALLBACK = {"Extreme": 3, "Severe": 2, "Moderate": 1}


def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def day_window(date, tz):
    start = datetime(date.year, date.month, date.day, tzinfo=ZoneInfo(tz))
    return start, start + timedelta(days=1)


def alert_overlaps(start, end, w_start, w_end):
    if start and start >= w_end:
        return False
    if end and end <= w_start:
        return False
    return True


def alerts_to_evidence(features, airport, w_start, w_end):
    out = []
    for f in features:
        p = f.get("properties", {})
        event = p.get("event", "Weather alert")
        sev = EVENT_SEVERITY.get(event, _NWS_SEV_FALLBACK.get(p.get("severity"), 0))
        if sev == 0:
            continue
        start = _dt(p.get("onset") or p.get("effective"))
        end = _dt(p.get("ends") or p.get("expires"))
        if not alert_overlaps(start, end, w_start, w_end):
            continue
        tz = ZoneInfo(airport.tz)
        fmt = lambda d: d.astimezone(tz).strftime("%a %b %d %H:%M") if d else "?"
        out.append(Evidence(
            source="NWS alert", airport=airport.iata, kind="weather",
            title=f"{event} near {airport.iata}",
            detail=(p.get("headline") or event)[:300],
            severity=sev, url=f.get("id") or p.get("@id", ""),
            window=f"{fmt(start)} to {fmt(end)} (local)",
        ))
    return out


def _wind_mph(period):
    nums = [int(n) for n in re.findall(r"\d+", period.get("windSpeed", ""))]
    gust = re.findall(r"gusts? (?:as high as|up to) (\d+) mph", period.get("detailedForecast", "").lower())
    return max(nums + [int(g) for g in gust] + [0])


def classify_period(p):
    """Return (precip_finding, wind_finding); each is None or (severity, label)."""
    pop = (p.get("probabilityOfPrecipitation") or {}).get("value") or 0
    text = f"{p.get('shortForecast', '')} {p.get('detailedForecast', '')}".lower()
    precip = None
    if "blizzard" in text:
        precip = (3, "blizzard conditions")
    elif "freezing rain" in text or "ice storm" in text or "sleet" in text:
        precip = (3 if pop >= 40 else 2, "freezing rain / ice")
    elif "heavy snow" in text:
        precip = (3, "heavy snow")
    elif "snow" in text and pop >= 50:
        precip = (2, f"snow ({pop}% chance)")
    elif "snow" in text and pop >= 20:
        precip = (1, f"possible snow ({pop}% chance)")
    elif "thunderstorm" in text and pop >= 60:
        precip = (2, f"thunderstorms ({pop}% chance)")
    elif "thunderstorm" in text:
        precip = (1, f"possible thunderstorms ({pop}% chance)")
    elif "dense fog" in text:
        precip = (2, "dense fog")
    wind = None
    w = _wind_mph(p)
    if w >= 45:
        wind = (3, f"wind up to {w} mph")
    elif w >= 35:
        wind = (2, f"wind up to {w} mph")
    elif w >= 25:
        wind = (1, f"wind up to {w} mph")
    return precip, wind


def forecast_to_evidence(periods, airport, date):
    day = [p for p in periods if p.get("startTime", "")[:10] == date.isoformat()]
    best_precip = best_wind = None
    for p in day:
        pr, wi = classify_period(p)
        if pr and (best_precip is None or pr[0] > best_precip[1][0]):
            best_precip = (p, pr)
        if wi and (best_wind is None or wi[0] > best_wind[1][0]):
            best_wind = (p, wi)
    out = []
    for kind_label, best in (("Forecast", best_precip), ("Forecast wind", best_wind)):
        if not best:
            continue
        p, (sev, label) = best
        out.append(Evidence(
            source="NWS forecast", airport=airport.iata, kind="weather",
            title=f"{kind_label}: {label} at {airport.iata}",
            detail=f"{p.get('name')}: {p.get('detailedForecast', '')}"[:300],
            # detail=f"{p.get('name')}: {p.get('shortForecast')}. {p.get('temperature')}°{p.get('temperatureUnit', 'F')}, wind {p.get('windSpeed')}.",
            severity=sev, url=f"{BASE}/points/{airport.lat:.4f},{airport.lon:.4f}",
            window=p.get("startTime", "")[:16].replace("T", " "),
        ))
    return out, day


def collect(airport, date):
    """Returns (evidence list, SourceStatus) for one airport."""
    name = "NWS"
    try:
        w_start, w_end = day_window(date, airport.tz)
        alerts = get(f"{BASE}/alerts/active", params={"point": f"{airport.lat:.4f},{airport.lon:.4f}"},
                     headers={"Accept": "application/geo+json"}).json().get("features", [])
        ev = alerts_to_evidence(alerts, airport, w_start, w_end)
        note = f"{airport.iata}: {len(alerts)} active alert(s) in area, {len(ev)} relevant to {date}"
        try:
            pts = get(f"{BASE}/points/{airport.lat:.4f},{airport.lon:.4f}",
                      headers={"Accept": "application/geo+json"}).json()["properties"]
            periods = get(pts["forecast"], headers={"Accept": "application/geo+json"}).json()["properties"]["periods"]
            fev, day = forecast_to_evidence(periods, airport, date)
            ev += fev
            if day:
                note += f"; forecast: {day[0].get('shortForecast')}"
            else:
                note += "; forecast does not cover this date yet"
        except Exception as e:  # forecast failing should not discard alerts
            note += f"; forecast failed ({type(e).__name__})"
        return ev, SourceStatus(name, "ok", note)
    except Exception as e:
        return [], SourceStatus(name, "failed", f"{airport.iata}: {type(e).__name__}: {e}")
