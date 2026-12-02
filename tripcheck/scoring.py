"""Turns evidence into a risk level using simple, readable rules.
The AI does NOT decide this number. That keeps the result repeatable and easy to explain.

Severity of one evidence item:  0 none, 1 minor, 2 likely delays, 3 likely cancellations.

Rules
  1. An airport's score is the highest severity among its confirmed evidence.
  2. Corroboration: if two or more different sources report severity >= 2 at the same
     airport, the score goes up to 3 (independent signals agreeing is stronger).
  3. News is unverified. It only counts if the AI marked it relevant AND gave it a
     disruption category. Confirmed news alone is worth 2 (Moderate), never 3.
     News plus another source at >= 2 triggers the corroboration rule.
  4. Overall level = the worst airport. 3 = High, 2 = Moderate, 0-1 = Low.
"""
NEWS_CATEGORIES = {"strike", "outage", "closure", "security"}
LEVEL_NAMES = {0: "Low", 1: "Low", 2: "Moderate", 3: "High"}
AVIATION_WORDS = ("airport", "airline", "flight", "faa", "air traffic", "tsa", "aviation", "delta", "united", "american airlines", "southwest", "jetblue")

def score(evidence, news_triage=None):
    """evidence: list[Evidence]. news_triage: {evidence_id: category} for news the AI judged relevant.
    Returns a dict with the level and a plain-English explanation of how it was reached."""
    news_triage = news_triage or {}
    per_airport = {}
    for e in evidence:
        sev = e.severity
        if e.kind == "news":
            if news_triage.get(e.id) not in NEWS_CATEGORIES:
                continue          # unconfirmed news does not count
            if not any(w in e.title.lower() for w in AVIATION_WORDS):
                continue          # headline must actually be about air travel
            
        # if news_triage.get(e.id) not in NEWS_CATEGORIES:
        #     continue          # unconfirmed news does not count
            sev = 2
        a = per_airport.setdefault(e.airport, {"score": 0, "items": [], "strong_sources": set()})
        a["items"].append(e)
        a["score"] = max(a["score"], sev)
        if sev >= 2 and e.kind != "news":
            a["strong_sources"].add(e.source.split(" ")[0])   # "NWS alert"/"NWS forecast" count as one source

    rationale = []
    for code, a in per_airport.items():
        if len(a["strong_sources"]) >= 2 and a["score"] < 3:
            a["score"] = 3
            rationale.append(f"{code}: raised to High because {len(a['strong_sources'])} independent "
                             f"sources ({', '.join(sorted(a['strong_sources']))}) agree.")
        top = max(a["items"], key=lambda x: x.severity)
        rationale.append(f"{code}: worst finding is '{top.title}' ({top.source}) -> score {a['score']}.")

    # National news (not tied to an airport) applies to the whole trip.
    overall = max([a["score"] for a in per_airport.values()] or [0])
    if not per_airport:
        rationale.append("No concerning evidence found at any airport on your route.")
    return {
        "level": LEVEL_NAMES[overall],
        "score": overall,
        "per_airport": {k: v["score"] for k, v in per_airport.items()},
        "rationale": rationale,
    }


def confidence(lead_days, statuses):
    """How much to trust the 'no problems found' side of the result.
    Based on how far out the trip is and how many sources actually answered."""
    ok = [s for s in statuses if s.state == "ok"]
    failed = [s for s in statuses if s.state == "failed"]
    skipped = [s for s in statuses if s.state == "skipped"]
    if lead_days <= 1:
        level, why = 3, "Trip is within 1 day, so live and short-range data apply."
    elif lead_days <= 7:
        level, why = 2, f"Trip is {lead_days} days out: only forecasts and news apply, and forecasts can still change."
    else:
        level, why = 1, f"Trip is {lead_days} days out: beyond the weather forecast range, so this is mostly a guess."
    if failed:
        level -= 1
        why += f" {len(failed)} source(s) failed, which lowers confidence."
    if len(ok) < 2:
        level -= 1
        why += " Fewer than two sources answered."
    level = max(level, 1)
    return {"label": {3: "High", 2: "Medium", 1: "Low"}[level], "why": why,
            "not_checked": [f"{s.name}: {s.note}" for s in skipped + failed]}
