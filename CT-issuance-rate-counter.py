#!/usr/bin/env python3
"""
CT-issuance-rate-counter
-----------------------
Counts NEW certificate issuances per interval for *.trycloudflare.com
(or any domain) via crt.sh. Measures the "tunnel factory" birth rate:
how many fresh hostnames enter the public CT logs per hour — the haystack
that CT-driven scanners and crawlers work through.

Usage:
    ./CT-issuance-rate-counter.py [domain] [interval_seconds] [max_minutes] [logfile]

Example:
    ./CT-issuance-rate-counter.py trycloudflare.com 300 720 ct-rate.log

Offset-pair usage (two witnesses, 2x resolution + cross-check):
    ./CT-issuance-rate-counter.py trycloudflare.com 300 720 rate-a.log &
    sleep 150
    ./CT-issuance-rate-counter.py trycloudflare.com 300 720 rate-b.log &

Notes:
  - Round 1 only establishes a baseline (new=0); counting starts round 2.
  - crt.sh caps results at 5000 rows; if a round hits the cap, counts for
    that interval are flagged as undercounts.
  - Be polite: default 300s interval. Don't run this at 60s — each poll
    pulls thousands of cert records. crt.sh WILL throttle you.
"""
import json
import sys
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone

DOMAIN = sys.argv[1] if len(sys.argv) > 1 else "trycloudflare.com"
INTERVAL = int(sys.argv[2]) if len(sys.argv) > 2 else 300
MAX_MIN = int(sys.argv[3]) if len(sys.argv) > 3 else 720
LOGFILE = sys.argv[4] if len(sys.argv) > 4 else None

CRT_CAP = 5000


def fetch_ids():
    q = urllib.parse.quote("%." + DOMAIN)
    url = "https://crt.sh/?q={}&output=json".format(q)
    req = urllib.request.Request(url, headers={"User-Agent": "CT-issuance-rate-counter"})
    with urllib.request.urlopen(req, timeout=40) as r:
        certs = json.load(r)
    ids = {c.get("id") for c in certs if c.get("id") is not None}
    return ids, len(certs)


def main():
    out = open(LOGFILE, "a") if LOGFILE else None

    def log(msg):
        line = "{} {}".format(datetime.now(timezone.utc).isoformat(timespec="seconds"), msg)
        print(line, flush=True)
        if out:
            out.write(line + "\n")
            out.flush()

    tries = max(1, MAX_MIN * 60 // INTERVAL)
    log("counting new certs for *.{} every {}s, up to {}min ({} rounds)".format(
        DOMAIN, INTERVAL, MAX_MIN, tries))

    seen = set()
    for i in range(1, tries + 1):
        try:
            ids, total = fetch_ids()
        except Exception as e:  # transient network/crt.sh hiccup: skip round
            log("round {}/{}: fetch error: {}".format(i, tries, e))
            time.sleep(INTERVAL)
            continue
        if i == 1:
            log("round {}/{}: baseline established ({} certs in window)".format(i, tries, total))
        else:
            new = ids - seen
            per_hour = len(new) * 3600.0 / INTERVAL
            flag = " [CAPPED - undercount likely]" if total >= CRT_CAP else ""
            log("round {}/{}: new={} (~{:.0f}/hour){}".format(i, tries, len(new), per_hour, flag))
        seen = ids
        time.sleep(INTERVAL)

    log("done")
    if out:
        out.close()


if __name__ == "__main__":
    main()
