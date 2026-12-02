"""Shared data shapes. Every data source returns the same two things:
a list of Evidence items and one SourceStatus."""
from dataclasses import dataclass, field
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@dataclass
class Evidence:
    source: str          # e.g. "NWS alert", "FAA", "AWC TAF", "News (GDELT)"
    airport: str         # IATA code, or "NATIONAL" for system-wide news
    kind: str            # "weather" | "airspace" | "news"
    title: str           # short headline
    detail: str          # one or two plain sentences
    severity: int        # 0-3 (see scoring.py)
    url: str = ""
    fetched_at: str = field(default_factory=now_iso)
    window: str = ""     # when the condition applies, if known
    id: str = ""         # assigned later: E1, E2...


@dataclass
class SourceStatus:
    name: str
    state: str           # "ok" | "failed" | "skipped"
    note: str = ""
