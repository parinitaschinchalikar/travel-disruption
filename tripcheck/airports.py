"""Small reference table of busy US airports (static lookup, not a risk signal).
Coordinates are approximate, which is fine for weather point lookups."""
from dataclasses import dataclass

_ROWS = """
ABQ|Albuquerque Intl Sunport|Albuquerque|NM|35.0402|-106.6090
ALB|Albany Intl|Albany|NY|42.7483|-73.8017
ANC|Ted Stevens Anchorage Intl|Anchorage|AK|61.1743|-149.9962
ATL|Hartsfield-Jackson Atlanta Intl|Atlanta|GA|33.6407|-84.4277
AUS|Austin-Bergstrom Intl|Austin|TX|30.1945|-97.6699
BDL|Bradley Intl|Hartford|CT|41.9389|-72.6832
BNA|Nashville Intl|Nashville|TN|36.1263|-86.6774
BOI|Boise Airport|Boise|ID|43.5644|-116.2228
BOS|Boston Logan Intl|Boston|MA|42.3656|-71.0096
BTV|Burlington Intl|Burlington|VT|44.4720|-73.1533
BUF|Buffalo Niagara Intl|Buffalo|NY|42.9405|-78.7322
BWI|Baltimore/Washington Intl|Baltimore|MD|39.1774|-76.6684
CHS|Charleston Intl|Charleston|SC|32.8986|-80.0405
CLE|Cleveland Hopkins Intl|Cleveland|OH|41.4117|-81.8498
CLT|Charlotte Douglas Intl|Charlotte|NC|35.2140|-80.9431
CMH|John Glenn Columbus Intl|Columbus|OH|39.9980|-82.8919
CVG|Cincinnati/Northern Kentucky Intl|Cincinnati|KY|39.0488|-84.6678
DAL|Dallas Love Field|Dallas|TX|32.8471|-96.8518
DCA|Reagan National|Washington|DC|38.8512|-77.0402
DEN|Denver Intl|Denver|CO|39.8561|-104.6737
DFW|Dallas/Fort Worth Intl|Dallas|TX|32.8998|-97.0403
DSM|Des Moines Intl|Des Moines|IA|41.5340|-93.6631
DTW|Detroit Metro Wayne County|Detroit|MI|42.2124|-83.3534
ELP|El Paso Intl|El Paso|TX|31.8072|-106.3776
EWR|Newark Liberty Intl|Newark|NJ|40.6895|-74.1745
FLL|Fort Lauderdale-Hollywood Intl|Fort Lauderdale|FL|26.0742|-80.1506
GRR|Gerald R. Ford Intl|Grand Rapids|MI|42.8808|-85.5228
HNL|Daniel K. Inouye Intl|Honolulu|HI|21.3187|-157.9224
HOU|William P. Hobby|Houston|TX|29.6454|-95.2789
IAD|Washington Dulles Intl|Washington|DC|38.9531|-77.4565
IAH|George Bush Intercontinental|Houston|TX|29.9902|-95.3368
IND|Indianapolis Intl|Indianapolis|IN|39.7173|-86.2944
JAX|Jacksonville Intl|Jacksonville|FL|30.4941|-81.6879
JFK|John F. Kennedy Intl|New York|NY|40.6413|-73.7781
LAS|Harry Reid Intl|Las Vegas|NV|36.0840|-115.1537
LAX|Los Angeles Intl|Los Angeles|CA|33.9416|-118.4085
LGA|LaGuardia|New York|NY|40.7769|-73.8740
MCI|Kansas City Intl|Kansas City|MO|39.2976|-94.7139
MCO|Orlando Intl|Orlando|FL|28.4312|-81.3081
MDW|Chicago Midway Intl|Chicago|IL|41.7868|-87.7522
MEM|Memphis Intl|Memphis|TN|35.0424|-89.9767
MIA|Miami Intl|Miami|FL|25.7959|-80.2870
MKE|Milwaukee Mitchell Intl|Milwaukee|WI|42.9472|-87.8966
MSN|Dane County Regional|Madison|WI|43.1399|-89.3375
MSP|Minneapolis-St Paul Intl|Minneapolis|MN|44.8848|-93.2223
MSY|Louis Armstrong New Orleans Intl|New Orleans|LA|29.9934|-90.2580
OAK|Oakland Intl|Oakland|CA|37.7213|-122.2208
OGG|Kahului|Maui|HI|20.8986|-156.4305
OKC|Will Rogers World|Oklahoma City|OK|35.3931|-97.6007
OMA|Eppley Airfield|Omaha|NE|41.3032|-95.8941
ORD|Chicago O'Hare Intl|Chicago|IL|41.9742|-87.9073
ORF|Norfolk Intl|Norfolk|VA|36.8946|-76.2012
PBI|Palm Beach Intl|West Palm Beach|FL|26.6832|-80.0956
PDX|Portland Intl|Portland|OR|45.5898|-122.5951
PHL|Philadelphia Intl|Philadelphia|PA|39.8744|-75.2424
PHX|Phoenix Sky Harbor Intl|Phoenix|AZ|33.4342|-112.0116
PIT|Pittsburgh Intl|Pittsburgh|PA|40.4915|-80.2329
PVD|T.F. Green Intl|Providence|RI|41.7240|-71.4282
PWM|Portland Intl Jetport|Portland|ME|43.6462|-70.3093
RDU|Raleigh-Durham Intl|Raleigh|NC|35.8776|-78.7875
RIC|Richmond Intl|Richmond|VA|37.5052|-77.3197
ROC|Greater Rochester Intl|Rochester|NY|43.1189|-77.6724
RSW|Southwest Florida Intl|Fort Myers|FL|26.5362|-81.7552
SAN|San Diego Intl|San Diego|CA|32.7338|-117.1933
SAT|San Antonio Intl|San Antonio|TX|29.5337|-98.4698
SAV|Savannah/Hilton Head Intl|Savannah|GA|32.1276|-81.2021
SDF|Louisville Muhammad Ali Intl|Louisville|KY|38.1744|-85.7360
SEA|Seattle-Tacoma Intl|Seattle|WA|47.4502|-122.3088
SFO|San Francisco Intl|San Francisco|CA|37.6213|-122.3790
SJC|San Jose Mineta Intl|San Jose|CA|37.3626|-121.9291
SLC|Salt Lake City Intl|Salt Lake City|UT|40.7899|-111.9791
SMF|Sacramento Intl|Sacramento|CA|38.6954|-121.5908
SNA|John Wayne Airport|Orange County|CA|33.6762|-117.8682
STL|St. Louis Lambert Intl|St. Louis|MO|38.7487|-90.3700
SYR|Syracuse Hancock Intl|Syracuse|NY|43.1112|-76.1063
TPA|Tampa Intl|Tampa|FL|27.9755|-82.5332
"""

_ICAO_OVERRIDE = {"HNL": "PHNL", "OGG": "PHOG", "ANC": "PANC"}

_STATE_TZ = {}
for _tz, _states in {
    "America/New_York": "NY MA MD VA DC OH PA NC SC GA FL MI IN KY CT RI VT ME NJ",
    "America/Chicago": "TX IL MO MN WI IA TN LA OK KS NE AL",
    "America/Denver": "CO UT NM ID",
    "America/Los_Angeles": "CA WA OR NV",
    "America/Phoenix": "AZ",
    "Pacific/Honolulu": "HI",
    "America/Anchorage": "AK",
}.items():
    for _s in _states.split():
        _STATE_TZ[_s] = _tz
_TZ_OVERRIDE = {"ELP": "America/Denver"}


@dataclass(frozen=True)
class Airport:
    iata: str
    icao: str
    name: str
    city: str
    state: str
    lat: float
    lon: float
    tz: str

    @property
    def label(self) -> str:
        return f"{self.iata} - {self.name} ({self.city}, {self.state})"


AIRPORTS = {}
for _line in _ROWS.strip().splitlines():
    _i, _n, _c, _s, _la, _lo = _line.split("|")
    AIRPORTS[_i] = Airport(
        iata=_i, icao=_ICAO_OVERRIDE.get(_i, "K" + _i), name=_n, city=_c,
        state=_s, lat=float(_la), lon=float(_lo),
        tz=_TZ_OVERRIDE.get(_i, _STATE_TZ[_s]),
    )

# Metro-area shortcuts, most-used airport first.
_ALIASES = {
    "nyc": ["JFK", "LGA", "EWR"], "new york": ["JFK", "LGA", "EWR"],
    "sf": ["SFO", "OAK", "SJC"], "san francisco": ["SFO", "OAK", "SJC"],
    "bay area": ["SFO", "OAK", "SJC"],
    "la": ["LAX", "SNA"], "los angeles": ["LAX", "SNA"],
    "dc": ["DCA", "IAD", "BWI"], "washington": ["DCA", "IAD", "BWI"],
    "chicago": ["ORD", "MDW"], "dallas": ["DFW", "DAL"],
    "houston": ["IAH", "HOU"], "miami": ["MIA", "FLL"],
}


def resolve(query: str) -> list:
    """Turn free text ('NYC', 'jfk', 'San Francisco, CA') into candidate airports."""
    q = (query or "").split(",")[0].strip().lower()
    if not q:
        return []
    if len(q) == 3 and q.upper() in AIRPORTS:
        return [AIRPORTS[q.upper()]]
    if q in _ALIASES:
        return [AIRPORTS[i] for i in _ALIASES[q]]
    hits = [a for a in AIRPORTS.values() if q in a.city.lower() or q in a.name.lower()]
    return sorted(hits, key=lambda a: (a.city.lower() != q, a.iata))
