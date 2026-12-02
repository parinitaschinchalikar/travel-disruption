"""Source 4: GDELT DOC API (news search). Free, no key.
News is noisy and unverified. Everything from here starts at severity 1 and is
only counted toward the risk level if the AI step confirms it is relevant."""
import time

from ..http_util import get
from ..models import Evidence, SourceStatus

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
TOPICS = '(delay OR strike OR closure OR outage OR shutdown OR "ground stop" OR evacuation OR "power outage")'
NATIONAL_QUERY = ('("air traffic control" OR FAA OR TSA OR airline OR airlines) '
                  '(strike OR shutdown OR outage OR "ground stop" OR "staffing shortage" OR "system failure")')
RATE_LIMIT_SECONDS = 8   # GDELT allows about 1 request per 8 seconds


def _articles(query, maxrecords=8):
    params = {"query": f"{query} sourcelang:english", "mode": "artlist", "format": "json",
              "maxrecords": maxrecords, "timespan": "3d", "sort": "datedesc"}
    r = get(URL, params=params, timeout=25, retries=1)
    try:
        return r.json().get("articles", []) or []
    except ValueError:
        # GDELT returns plain text for rate-limit and bad-query errors
        raise RuntimeError(f"GDELT said: {r.text[:120]}")


def _to_evidence(arts, airport_code, seen):
    out = []
    for a in arts:
        title = (a.get("title") or "").strip()
        key = title.lower()
        if not title or key in seen:
            continue
        seen.add(key)
        d = a.get("seendate", "")
        when = f"{d[:4]}-{d[4:6]}-{d[6:8]} {d[9:11]}:{d[11:13]} UTC" if len(d) >= 13 else ""
        out.append(Evidence(
            source="News (GDELT)", airport=airport_code, kind="news",
            title=title[:160], detail=f"Published by {a.get('domain', 'unknown')} ({when}). Unverified headline.",
            severity=1, url=a.get("url", ""), window=when,
        ))
    return out


def collect(airports, date, lead_days):
    name = "GDELT news"
    ev, seen, notes, failures = [], set(), [], 0
    queries = [(a.iata, f'("{a.name}" OR "{a.city} airport") {TOPICS}') for a in airports]
    queries.append(("NATIONAL", NATIONAL_QUERY))
    for i, (code, q) in enumerate(queries):
        if i:
            time.sleep(RATE_LIMIT_SECONDS)
        try:
            try:
                arts = _articles(q)
            except Exception:
                time.sleep(10)          # likely rate limit: wait, then try once more
                arts = _articles(q)
            found = _to_evidence(arts, code, seen)
            ev += found
            notes.append(f"{code}: {len(found)} headline(s)")
        except Exception as e:
            failures += 1
            status = getattr(getattr(e, "response", None), "status_code", "")
            notes.append(f"{code}: failed ({type(e).__name__} {status})")
    
    # for i, (code, q) in enumerate(queries):
    #     if i:
    #         time.sleep(RATE_LIMIT_SECONDS)
    #     try:
    #         found = _to_evidence(_articles(q), code, seen)
    #         ev += found
    #         notes.append(f"{code}: {len(found)} headline(s)")
    #     except Exception as e:
    #         failures += 1
    #         notes.append(f"{code}: failed ({type(e).__name__})")
    if failures == len(queries):
        return ev, SourceStatus(name, "failed", "; ".join(notes))
    note = "; ".join(notes) + ("; some queries failed" if failures else "")
    return ev, SourceStatus(name, "ok", note)
