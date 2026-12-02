import time
from datetime import date
from tripcheck.airports import AIRPORTS
from tripcheck.sources import gdelt
t = time.time()
ev, st = gdelt.collect([AIRPORTS["JFK"]], date.today(), 1)
print(st, round(time.time() - t), "seconds")
for e in ev[:5]:
    print("-", e.title, "|", e.url)