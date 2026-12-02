"""Glue: resolve -> collect from all sources in parallel -> AI triage/summary -> score -> result."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from zoneinfo import ZoneInfo

from . import ai, scoring
from .models import SourceStatus
from .sources import awc, faa, gdelt, nws


def _merge_nws(results):
    ev = [e for r in results for e in r[0]]
    states = [r[1].state for r in results]
    notes = " | ".join(r[1].note for r in results)
    state = "failed" if all(s == "failed" for s in states) else "ok"
    if state == "ok" and "failed" in states:
        notes += " (partial: some airports failed)"
    return ev, SourceStatus("NWS", state, notes)


def assess(airports, date):
    """airports: ordered list of Airport (origin, [connection], destination). date: datetime.date."""
    today = datetime.now(ZoneInfo(airports[0].tz)).date()
    lead = (date - today).days
    if lead < 0:
        raise ValueError("Travel date is in the past.")

    with ThreadPoolExecutor(max_workers=6) as pool:
        nws_f = [pool.submit(nws.collect, a, date) for a in airports]
        faa_f = pool.submit(faa.collect, airports, date, lead)
        awc_f = pool.submit(awc.collect, airports, date, lead)
        gdl_f = pool.submit(gdelt.collect, airports, date, lead)
        nws_res = _merge_nws([f.result() for f in nws_f])
        others = [faa_f.result(), awc_f.result(), gdl_f.result()]

    evidence, statuses = [], []
    for ev, st in [nws_res] + others:
        evidence += ev
        statuses.append(st)

    # Stable ids: worst first, so E1 is the most serious item.
    evidence.sort(key=lambda e: (-e.severity, e.airport, e.source))
    for i, e in enumerate(evidence, 1):
        e.id = f"E{i}"

    route = " -> ".join(a.iata for a in airports)
    analysis, ai_error = ai.analyse(route, date.isoformat(), lead, evidence)
    triage = {k: v for k, v in (analysis or {}).get("news_triage", {}).items()}

    result = scoring.score(evidence, triage)
    conf = scoring.confidence(lead, statuses)
    if not any(s.state == "ok" for s in statuses):
        # Nothing answered. "Low risk" would be a false all-clear, so say we don't know.
        result["level"], result["score"] = "Unknown", -1
        result["rationale"] = ["No data source answered, so no assessment is possible."]
        analysis = None
    ai_used = analysis is not None
    if not ai_used:
        analysis = ai.fallback(result["level"], evidence)

    return {
        "route": route, "date": date.isoformat(), "lead_days": lead,
        "level": result["level"], "score": result["score"], "per_airport": result["per_airport"],
        "rationale": result["rationale"], "confidence": conf,
        "analysis": analysis, "ai_used": ai_used, "ai_error": ai_error,
        "statuses": [asdict(s) for s in statuses],
        "evidence": [asdict(e) for e in evidence],
        "airports": [a.label for a in airports],
    }
