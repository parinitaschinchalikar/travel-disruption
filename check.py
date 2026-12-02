from datetime import date, timedelta
from tripcheck.airports import AIRPORTS
from tripcheck.sources import nws, faa, awc, gdelt
d = date.today() + timedelta(days=1)
a = [AIRPORTS["JFK"], AIRPORTS["SFO"]]
print("NWS:", nws.collect(a[0], d))
print("FAA:", faa.collect(a, d, 1))
print("AWC:", awc.collect(a, d, 1))
print("GDELT:", gdelt.collect(a, d, 1))