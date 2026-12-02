"""Offline tests for the PARSING and SCORING logic only.
These feed small hand-written snippets shaped like the real API responses into the parsers.
The app itself never uses fixtures: it always calls the live APIs.
Run:  python -m pytest -q"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tripcheck import ai, scoring
from tripcheck.airports import AIRPORTS, resolve
from tripcheck.models import Evidence, SourceStatus
from tripcheck.sources import awc, faa, nws

JFK, LAX = AIRPORTS["JFK"], AIRPORTS["LAX"]

FAA_XML = """<AIRPORT_STATUS_INFORMATION><Update_Time>Nov 20 2026</Update_Time>
<Delay_type><Name>Airport Closures</Name><Airport_Closure_List>
 <Airport><ARPT>LAX</ARPT><Reason>!LAX AD AP CLSD TO NON SKED TRANSIENT GA ACFT</Reason></Airport>
 <Airport><ARPT>JFK</ARPT><Reason>!JFK AD AP CLSD DUE SNOW</Reason></Airport></Airport_Closure_List></Delay_type>
<Delay_type><Name>Ground Stops</Name><Ground_Stop_List>
 <Program><ARPT>JFK</ARPT><Reason>thunderstorms</Reason><End_Time>5:00 pm EST</End_Time></Program></Ground_Stop_List></Delay_type>
<Delay_type><Name>Ground Delay Programs</Name><Ground_Delay_List>
 <Ground_Delay><ARPT>LAX</ARPT><Reason>low ceilings</Reason><Avg>1 hour and 45 minutes</Avg></Ground_Delay></Ground_Delay_List></Delay_type>
</AIRPORT_STATUS_INFORMATION>"""


def test_faa_ignores_ga_only_closure_but_keeps_real_ones():
    ev = faa.parse(FAA_XML, {"JFK": JFK, "LAX": LAX})
    titles = [(e.airport, e.severity, e.title) for e in ev]
    assert not any("Closure" in t and a == "LAX" for a, _, t in titles)   # GA-only closure ignored
    assert ("JFK", 3, "FAA Airport Closure at JFK") in titles
    assert ("JFK", 3, "FAA Ground Stop at JFK") in titles
    assert ("LAX", 3, "FAA Ground Delay Program at LAX") in titles        # avg 105 min -> severity 3


def test_faa_minutes():
    assert faa.minutes("1 hour and 15 minutes") == 75
    assert faa.minutes("46 minutes") == 46
    assert faa.minutes("") is None


def test_nws_alert_must_overlap_travel_day():
    feat = lambda ev, on, end: {"id": "x", "properties": {"event": ev, "headline": "h", "onset": on, "ends": end}}
    day = date(2026, 11, 21)
    w0, w1 = nws.day_window(day, JFK.tz)
    ok = nws.alerts_to_evidence([feat("Winter Storm Warning", "2026-11-21T03:00:00-05:00", "2026-11-22T03:00:00-05:00")], JFK, w0, w1)
    past = nws.alerts_to_evidence([feat("Winter Storm Warning", "2026-11-19T03:00:00-05:00", "2026-11-20T03:00:00-05:00")], JFK, w0, w1)
    junk = nws.alerts_to_evidence([feat("Small Craft Advisory", "2026-11-21T03:00:00-05:00", "2026-11-22T03:00:00-05:00")], JFK, w0, w1)
    assert len(ok) == 1 and ok[0].severity == 3
    assert past == [] and junk == []


def test_nws_forecast_classification():
    p = {"name": "Saturday", "startTime": "2026-11-21T06:00:00-05:00", "shortForecast": "Heavy Snow",
         "detailedForecast": "Heavy snow. Wind gusts as high as 40 mph.", "windSpeed": "15 to 25 mph",
         "probabilityOfPrecipitation": {"value": 90}, "temperature": 28, "temperatureUnit": "F"}
    ev, day = nws.forecast_to_evidence([p], JFK, date(2026, 11, 21))
    assert len(day) == 1
    assert {e.severity for e in ev} == {3, 2}   # heavy snow = 3, 40 mph gusts = 2


def test_awc_taf_thunderstorm_and_prob_downgrade():
    base = {"icaoId": "KJFK", "rawTAF": "TAF ...", "fcsts": [
        {"timeFrom": 1795240800, "timeTo": 1795262400, "wspd": 8, "wgst": None, "visib": "6+", "wxString": "TSRA", "probability": None}]}
    # 1795240800 = 2026-11-21 06:00 UTC = 01:00 local on Nov 21
    ev = awc.taf_to_evidence([base], {"KJFK": JFK}, date(2026, 11, 21))
    assert len(ev) == 1 and ev[0].severity == 2
    base["fcsts"][0]["probability"] = 30
    ev = awc.taf_to_evidence([base], {"KJFK": JFK}, date(2026, 11, 21))
    assert ev[0].severity == 1                    # PROB30 only a possibility


def _e(i, src, airport, sev, kind="weather"):
    return Evidence(source=src, airport=airport, kind=kind, title=f"t{i}", detail="d", severity=sev, id=f"E{i}")


def test_scoring_levels_and_corroboration():
    assert scoring.score([])["level"] == "Low"
    assert scoring.score([_e(1, "NWS alert", "JFK", 2)])["level"] == "Moderate"
    assert scoring.score([_e(1, "NWS alert", "JFK", 3)])["level"] == "High"
    both = scoring.score([_e(1, "NWS alert", "JFK", 2), _e(2, "FAA", "JFK", 2)])
    assert both["level"] == "High"                # two independent sources agree
    same = scoring.score([_e(1, "NWS alert", "JFK", 2), _e(2, "NWS forecast", "JFK", 2)])
    assert same["level"] == "Moderate"           # same source twice is not corroboration


def test_unconfirmed_news_does_not_count():
    news = _e(1, "News (GDELT)", "JFK", 1, kind="news")
    news.title = "Airport strike at JFK"
    assert scoring.score([news])["level"] == "Low"
    assert scoring.score([news], {"E1": "irrelevant"})["level"] == "Low"
    assert scoring.score([news], {"E1": "strike"})["level"] == "Moderate"   # never High on news alone


def test_confidence_drops_with_lead_time_and_failures():
    ok = SourceStatus("NWS", "ok"); bad = SourceStatus("FAA", "failed", "x"); sk = SourceStatus("AWC", "skipped", "y")
    assert scoring.confidence(1, [ok, ok, ok])["label"] == "High"
    assert scoring.confidence(10, [ok, bad])["label"] == "Low"
    assert scoring.confidence(3, [ok, ok, sk])["label"] == "Medium"


def test_ai_validation_removes_made_up_citations():
    evs = [_e(1, "NWS alert", "JFK", 3)]
    raw = {"summary": "s", "risks": [{"title": "ok", "why": "w", "evidence_ids": ["E1"]},
                                     {"title": "fake", "why": "w", "evidence_ids": ["E99"]}],
           "actions": [], "news_triage": []}
    clean, problems = ai.validate(raw, evs)
    assert [r["title"] for r in clean["risks"]] == ["ok"] and problems


def test_ai_json_extraction_handles_code_fences():
    assert ai._extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_airport_resolution():
    assert [a.iata for a in resolve("NYC")] == ["JFK", "LGA", "EWR"]
    assert resolve("sfo")[0].iata == "SFO"
    assert resolve("San Francisco, CA")[0].iata == "SFO"
    assert resolve("zzzz") == []


def test_no_data_means_unknown_not_low(monkeypatch):
    from datetime import timedelta
    from tripcheck import pipeline
    dead = lambda *a, **k: ([], SourceStatus("X", "failed", "down"))
    monkeypatch.setattr(pipeline.nws, "collect", dead)
    monkeypatch.setattr(pipeline.faa, "collect", dead)
    monkeypatch.setattr(pipeline.awc, "collect", dead)
    monkeypatch.setattr(pipeline.gdelt, "collect", dead)
    monkeypatch.setattr(pipeline.ai, "provider", lambda: None)
    r = pipeline.assess([JFK, LAX], date.today() + timedelta(days=1))
    assert r["level"] == "Unknown"
