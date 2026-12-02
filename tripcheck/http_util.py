import os
import time

import requests

# NWS asks every client to identify itself. Set CONTACT_EMAIL in your environment.
UA = f"travel-risk-prototype/0.1 ({os.getenv('CONTACT_EMAIL', 'set-CONTACT_EMAIL@example.com')})"


def get(url, params=None, timeout=15, retries=1, headers=None):
    """GET with a timeout and one retry. Raises requests.RequestException on failure."""
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    last = None
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, params=params, headers=h, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            if attempt < retries:
                time.sleep(1.0)
    raise last
