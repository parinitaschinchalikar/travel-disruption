"""Source 3: Aviation Weather Center (aviationweather.gov). Free, no key, JSON.
METAR = what the airport weather is right now (only used if the trip is today).
TAF   = the airport's own forecast, about 24-30 hours ahead (used if the trip is today or tomorrow)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ..http_util import get
from ..models import Evidence, SourceStatus

BASE = "https://aviationweather.gov/api/data"


def _vis(v):
    """Visibility in miles; '6+' -> 6.0; None -> None."""
    if v is None:
        return None
    try:
        return float(str(v).replace("+", ""))
    except ValueError:
        return None


def _rate(wspd, wgst, vis, wx):
    """Return (severity, reasons) for one set of conditions. Wind in knots."""
    reasons, sev = [], 0

    def bump(level, why):
        nonlocal sev
        sev = max(sev, level)
        reasons.append(why)

    gust = max(wgst or 0, wspd or 0)
    if gust >= 40:
        bump(3, f"wind/gusts {gust} kt")
    elif gust >= 30:
        bump(2, f"wind/gusts {gust} kt")
    if vis is not None and vis < 1:
        bump(2, f"visibility {vis} mi")
    elif vis is not None and vis < 3:
        bump(1, f"visibility {vis} mi")
    wx = (wx or "").upper()
    if "FZRA" in wx or "FZDZ" in wx or "+SN" in wx or "BLSN" in wx or "GR" in wx.split():
        bump(3, f"weather: {wx}")
    elif "TS" in wx:
        bump(2, "thunderstorms")
    elif "SN" in wx or "PL" in wx:
        bump(2, f"snow/ice pellets ({wx})")
    return sev, reasons


def metar_to_evidence(records, by_icao):
    out = []
    for r in records:
        a = by_icao.get(r.get("icaoId"))
        if not a:
            continue
        sev, reasons = _rate(r.get("wspd"), r.get("wgst"), _vis(r.get("visib")), None)
        cat = r.get("fltCat")
        if cat == "LIFR":
            sev = max(sev, 2)
            reasons.append("very low cloud/visibility (LIFR)")
        elif cat == "IFR":
            sev = max(sev, 1)
            reasons.append("low cloud/visibility (IFR)")
        if sev == 0:
            continue
        out.append(Evidence(
            source="AWC METAR", airport=a.iata, kind="weather",
            title=f"Current airport weather at {a.iata}: {', '.join(reasons)}",
            detail=r.get("rawOb", "")[:300], severity=sev,
            url=f"{BASE}/metar?ids={a.icao}&format=json", window="now",
        ))
    return out


def taf_to_evidence(records, by_icao, date):
    out = []
    for r in records:
        a = by_icao.get(r.get("icaoId"))
        if not a:
            continue
        tz = ZoneInfo(a.tz)
        w0 = datetime(date.year, date.month, date.day, tzinfo=tz)
        w1 = w0 + timedelta(days=1)
        worst = (0, [], None)
        for f in r.get("fcsts", []):
            t0 = datetime.fromtimestamp(f["timeFrom"], tz)
            t1 = datetime.fromtimestamp(f["timeTo"], tz)
            if t1 <= w0 or t0 >= w1:
                continue
            sev, reasons = _rate(f.get("wspd"), f.get("wgst"), _vis(f.get("visib")), f.get("wxString"))
            prob = f.get("probability")
            if prob and sev:           # PROB30/40 groups are only possibilities
                sev = max(1, sev - 1)
                reasons = [f"{x} (only {prob}% probability)" for x in reasons]
            if sev > worst[0]:
                worst = (sev, reasons, (t0, t1))
        if worst[0] == 0:
            continue
        sev, reasons, (t0, t1) = worst
        out.append(Evidence(
            source="AWC TAF", airport=a.iata, kind="weather",
            title=f"Airport forecast at {a.iata}: {', '.join(reasons)}",
            detail=(r.get("rawTAF") or "")[:300], severity=sev,
            url=f"{BASE}/taf?ids={a.icao}&format=json",
            window=f"{t0:%a %H:%M} to {t1:%a %H:%M} local",
        ))
    return out


def collect(airports, date, lead_days):
    name = "AWC"
    if lead_days > 1:
        return [], SourceStatus(name, "skipped",
                                f"Airport forecasts only reach about 30 hours; trip is {lead_days} days out.")
    by_icao = {a.icao: a for a in airports}
    ids = ",".join(by_icao)
    ev, notes = [], []
    try:
        taf = get(f"{BASE}/taf", params={"ids": ids, "format": "json"}).json()
        t_ev = taf_to_evidence(taf if isinstance(taf, list) else [], by_icao, date)
        ev += t_ev
        notes.append(f"TAF: {len(taf)} forecast(s), {len(t_ev)} concerning")
        if lead_days == 0:
            metar = get(f"{BASE}/metar", params={"ids": ids, "format": "json"}).json()
            m_ev = metar_to_evidence(metar if isinstance(metar, list) else [], by_icao)
            ev += m_ev
            notes.append(f"METAR: {len(metar)} report(s), {len(m_ev)} concerning")
        return ev, SourceStatus(name, "ok", "; ".join(notes))
    except Exception as e:
        return ev, SourceStatus(name, "failed", f"{type(e).__name__}: {e}")
