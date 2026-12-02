# Trip Disruption Check

Enter a US route and date. The app checks live weather, FAA airport status, airport forecasts and news,
then shows: is there a meaningful risk, what the risks are, the evidence, and what to do.

## Run it
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export CONTACT_EMAIL=you@yourmail.com                  # NWS asks clients to identify themselves
export ANTHROPIC_API_KEY=...                           # OR: export GEMINI_API_KEY=... (free tier)
streamlit run app.py
python -m pytest -q                                    # offline tests of parsing + scoring
```
Without an AI key the app still works: it shows a rules-based summary and says the AI step is off.

## Data sources (all free, no purchase)
| Source | Used for | Reach |
|---|---|---|
| NWS api.weather.gov | Active alerts + daily forecast per airport | ~7 days |
| FAA NAS Status | Ground stops, delay programs, closures | Live only (today/tomorrow) |
| Aviation Weather Center | METAR (now) + TAF (airport forecast) | ~30 hours |
| GDELT DOC API | Recent news: strikes, outages, closures | Last 3 days |

## How it decides
1. Collect evidence from all sources in parallel. Each item gets severity 0-3 from fixed rules (`scoring.py`, `sources/`).
2. AI reads the evidence only: triages the news (is it about my airports/date? what kind?), writes the summary and actions, and must cite evidence ids. Citations are validated; made-up ones are dropped.
3. Level comes from rules, not the AI: worst airport wins; two independent sources agreeing raises it to High; news alone caps at Moderate.
4. If no source answers, the result is "Unknown", never "Low".
5. Confidence falls with lead time and with failed sources. Skipped sources are listed as "not checked".

## Known limits (say these in the demo)
- Airport-level, not flight-level: no airline, flight number or crew/aircraft data.
- Assumes air travel. Connections are supported only as an extra airport to check.
- FAA/METAR/TAF cannot see beyond ~1-2 days; far-out trips rely on forecast + news only.
- Severity thresholds are hand-set, not tuned against historical delay data.
- News headlines are unverified; the AI can misjudge relevance.
- Airport table has ~75 airports; coordinates are approximate.
