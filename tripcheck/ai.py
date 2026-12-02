"""The AI step. Two jobs, both on messy text where rules do badly:
  1. Triage news headlines: is this really about my airports and the travel date, and what kind of problem is it?
  2. Write a short, plain-English explanation and recommended actions that cite the evidence.
Guard rails: it only sees the collected evidence, must cite evidence ids, its output is validated,
and if the AI is unavailable the app falls back to a rules-only summary (and says so)."""
import json
import os

import requests

SYSTEM = """You are a travel-risk analyst for a company's Operations team.
Use ONLY the evidence items provided. Never invent flights, airlines, times or facts.
Every risk and every action must cite evidence ids (like "E3") that support it.
If evidence is thin, old, or missing, say that plainly. Do not say "no risk"; say "no evidence found".
Do NOT state an overall risk level. It is calculated separately.
News items (source "News (GDELT)") are unverified headlines. For each one, decide if it is actually about
the traveller's airports or the whole US air system AND relevant to the travel date. Give a category:
strike, outage, closure, security, weather, other, or irrelevant.
Outage, strike, closure or security counts only if the headline is about airlines, airports, air traffic control or air travel. Otherwise use irrelevant.
Separate conditions happening now from conditions forecast for the travel date. Do not say the traveller's flight faces something that is only happening now.
A headline counts for a specific airport only if it names that airport or its city. Otherwise use other.
If a headline says the issue was resolved, or it happened before the travel date, use irrelevant.
Write in simple, short English with no jargon. Return JSON only, in exactly this shape:
{"summary": "2-4 sentences",
 "risks": [{"title": "", "why": "", "likelihood": "low|medium|high", "evidence_ids": ["E1"]}],
 "actions": [{"action": "", "when": "now|before_trip|day_of", "reason": "", "evidence_ids": ["E1"]}],
 "news_triage": [{"id": "E5", "category": "strike|outage|closure|security|weather|other|irrelevant", "why": ""}],
 "caveats": ["what this analysis cannot tell the traveller"]}"""

def provider():
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    return None


def _call_llm(system, user):
    p = provider()
    if p == "anthropic":
        import anthropic
        client = anthropic.Anthropic()
        msg = client.messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"), max_tokens=2000,
            system=system, messages=[{"role": "user", "content": user}], timeout=60)
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    if p == "gemini":
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=60,
            json={"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"parts": [{"text": user}]}],
                  "generationConfig": {"responseMimeType": "application/json"}})
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    raise RuntimeError("No AI key set (ANTHROPIC_API_KEY or GEMINI_API_KEY).")


def _extract_json(text):
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no JSON object in AI reply")
    return json.loads(text[a:b + 1])


def _evidence_block(evidence):
    lines = []
    for e in evidence:
        lines.append(f"[{e.id}] source={e.source} | airport={e.airport} | severity={e.severity} | "
                     f"when={e.window or 'n/a'} | {e.title} | {e.detail}")
    return "\n".join(lines) if lines else "(no evidence items were found)"


def validate(raw, evidence):
    """Drop anything the AI cites that does not exist. Returns (clean dict, list of problems)."""
    valid_ids = {e.id for e in evidence}
    news_ids = {e.id for e in evidence if e.kind == "news"}
    problems = []

    def clean_ids(ids):
        ids = [i for i in (ids or []) if isinstance(i, str)]
        bad = [i for i in ids if i not in valid_ids]
        if bad:
            problems.append(f"AI cited unknown evidence {bad}; removed.")
        return [i for i in ids if i in valid_ids]

    risks = []
    for r in raw.get("risks", []) or []:
        ids = clean_ids(r.get("evidence_ids"))
        if not ids:
            problems.append(f"Dropped risk '{r.get('title', '?')}' because it cites no valid evidence.")
            continue
        risks.append({"title": str(r.get("title", "")), "why": str(r.get("why", "")),
                      "likelihood": r.get("likelihood", "medium"), "evidence_ids": ids})
    actions = []
    for a in raw.get("actions", []) or []:
        actions.append({"action": str(a.get("action", "")), "when": a.get("when", ""),
                        "reason": str(a.get("reason", "")), "evidence_ids": clean_ids(a.get("evidence_ids"))})
    triage = {}
    for t in raw.get("news_triage", []) or []:
        if t.get("id") in news_ids:
            triage[t["id"]] = str(t.get("category", "irrelevant")).lower()
    return {"summary": str(raw.get("summary", "")), "risks": risks, "actions": actions,
            "news_triage": triage, "caveats": [str(c) for c in raw.get("caveats", []) or []]}, problems


def analyse(route_text, date_text, lead_days, evidence):
    """Returns (analysis dict or None, error string or None)."""
    if provider() is None:
        return None, "No AI key configured."
    user = (f"Trip: {route_text}\nTravel date: {date_text} ({lead_days} day(s) from today)\n\n"
            f"EVIDENCE:\n{_evidence_block(evidence)}")
    try:
        raw = _extract_json(_call_llm(SYSTEM, user))
        clean, problems = validate(raw, evidence)
        clean["validation_notes"] = problems
        return clean, None
    except requests.HTTPError as e:
        return None, f"HTTP {e.response.status_code} from AI provider"
    except Exception as e:
        return None, type(e).__name__
    
    # except Exception as e:
    #     return None, f"{type(e).__name__}: {e}"


def fallback(level, evidence, news_triage_unused=None):
    """Rules-only explanation used when the AI is unavailable or fails. Clearly labelled in the UI."""
    risks = []
    for e in sorted((x for x in evidence if x.kind != "news" and x.severity >= 1), key=lambda x: -x.severity)[:6]:
        risks.append({"title": e.title, "why": e.detail, "likelihood": {1: "low", 2: "medium", 3: "high"}[e.severity],
                      "evidence_ids": [e.id]})
    actions = {
        "High": [{"action": "Contact your airline or travel desk now and ask about rebooking or an earlier flight.",
                  "when": "now", "reason": "Serious disruption signals were found.", "evidence_ids": []}],
        "Moderate": [{"action": "Allow extra time, sign up for airline alerts, and recheck the day before.",
                      "when": "before_trip", "reason": "Some delay signals were found.", "evidence_ids": []}],
        "Unknown": [{"action": "We could not reach any data source. Check your airline's app and weather.gov directly, then retry.",
                     "when": "now", "reason": "No assessment was possible.", "evidence_ids": []}],
        "Low": [{"action": "No action needed. Recheck the day before you travel.",
                 "when": "before_trip", "reason": "No meaningful signals found.", "evidence_ids": []}],
    }[level]
    return {"summary": "Rules-only summary (AI step unavailable). See the evidence below.",
            "risks": risks, "actions": actions, "news_triage": {}, "caveats": [], "validation_notes": []}
