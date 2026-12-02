"""Source 2: FAA National Airspace System Status. Free, no key, XML.
Live only: it says what is happening NOW (ground stops, delay programs, closures),
so it is only used when the trip is today or tomorrow."""
import re
import xml.etree.ElementTree as ET

from ..http_util import get
from ..models import Evidence, SourceStatus

URL = "https://nasstatus.faa.gov/api/airport-status-information"
PAGE = "https://nasstatus.faa.gov/"


def minutes(text):
    """'1 hour and 15 minutes' -> 75. Returns None if no number found."""
    if not text:
        return None
    h = re.search(r"(\d+)\s*hour", text)
    m = re.search(r"(\d+)\s*min", text)
    if not h and not m:
        return None
    return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)


def _flatten(el):
    d = {}
    for node in el.iter():
        if node is el:
            continue
        txt = (node.text or "").strip()
        if txt:
            d[node.tag] = txt
        for k, v in node.attrib.items():
            d[f"{node.tag}.{k}"] = v
    return d


def parse(xml_text, wanted):
    """wanted: {iata: Airport}. Returns a list of Evidence for those airports only."""
    root = ET.fromstring(xml_text)
    updated = (root.findtext("Update_Time") or "").strip()
    out = []
    for dt in root.iter("Delay_type"):
        kind_name = (dt.findtext("Name") or "FAA program").strip()
        low = kind_name.lower()
        for container in dt:
            if container.tag == "Name":
                continue
            for item in container:
                iata = (item.findtext("ARPT") or "").strip().upper()
                if iata not in wanted:
                    continue
                d = _flatten(item)
                reason = d.get("Reason", "")
                if "closure" in low:
                    # Many closure entries are just "closed to non-scheduled general aviation".
                    # That does not affect airline passengers, so ignore those.
                    if re.search(r"\bGA\b|TRANSIENT|NON SKED", reason.upper()):
                        continue
                    sev = 3
                elif "ground stop" in low:
                    sev = 3
                elif "ground delay" in low:
                    avg = minutes(d.get("Avg"))
                    sev = 3 if (avg and avg >= 90) else 2
                else:
                    mx = minutes(d.get("Max")) or minutes(d.get("Min"))
                    sev = 3 if (mx and mx >= 90) else 2 if (mx is None or mx >= 45) else 1
                facts = "; ".join(f"{k}: {v}" for k, v in d.items() if k != "ARPT")[:300]
                out.append(Evidence(
                    source="FAA", airport=iata, kind="airspace",
                    title=f"FAA {kind_name.rstrip('s')} at {iata}",
                    detail=facts or "FAA reports an active program.",
                    severity=sev, url=PAGE, window=f"live as of {updated}" if updated else "live",
                ))
    return out


def collect(airports, date, lead_days):
    name = "FAA"
    if lead_days > 1:
        return [], SourceStatus(name, "skipped",
                                f"Live-only data; trip is {lead_days} days out, so it cannot tell us anything yet.")
    try:
        xml_text = get(URL, headers={"Accept": "application/xml"}).text
        wanted = {a.iata: a for a in airports}
        ev = parse(xml_text, wanted)
        if lead_days >= 1:
         for e in ev:
             e.severity = min(e.severity, 1)
             e.title += " (live now; your trip is later)"
        return ev, SourceStatus(name, "ok", f"{len(ev)} active program(s) at your airports.")
    except Exception as e:
        return [], SourceStatus(name, "failed", f"{type(e).__name__}: {e}")
