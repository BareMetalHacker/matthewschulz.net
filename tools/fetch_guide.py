#!/usr/bin/env python3
"""fetch_guide.py — downloads the Field Guide's published markdown and register rows for build_site.py.

usage: python3 fetch_guide.py DATA_DIR      (run after fetch_zenodo.py, which writes DATA_DIR/zen/)

site_guide.txt names the guide's concept DOI and two files of its latest record. This takes each from that record,
checks it against Zenodo's md5, and writes DATA_DIR/guide/<record id>__<file name>.
Matthew "Bear" Schulz, with Claude (Anthropic) · mattschulz97@protonmail.com · https://matthewschulz.net"""
import glob, hashlib, json, os, subprocess, sys, time

D = sys.argv[1]
os.makedirs(f"{D}/guide", exist_ok=True)
LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_guide.txt")

def get(url, out):
    for attempt in range(7):
        r = subprocess.run(["curl", "-sS", "-m", "300", "-L", "--fail", "-o", out, url], capture_output=True)
        if r.returncode == 0: return
        time.sleep(5 * (attempt + 1))
    raise SystemExit(f"failed: {url}\n{r.stderr.decode()[:300]}")

latest = {}
for f in glob.glob(f"{D}/zen/name_p*.json"):
    for h in json.load(open(f))["hits"]["hits"]:
        latest[h["conceptdoi"]] = h
n = 0
for line in open(LIST, encoding="utf-8"):
    if not line.strip() or line.startswith("#"): continue
    concept, *keys = line.rstrip("\n").split("\t")
    h = latest[concept]
    for key in keys:
        x = next((x for x in h["files"] if x["key"] == key), None)
        if x is None:
            raise SystemExit(f"site_guide.txt names {key}, but the latest record of {concept} (record {h['id']}) has no file of that name; "
                             f"its files are: {', '.join(sorted(y['key'] for y in h['files']))}")
        fn = f"{D}/guide/{h['id']}__{key}"
        if not (os.path.exists(fn) and os.path.getsize(fn) == x["size"]):
            get(x["links"]["self"], fn)
        if "md5:" + hashlib.md5(open(fn, "rb").read()).hexdigest() != x["checksum"]:
            raise SystemExit(f"checksum mismatch {fn}")
        n += 1
print(f"guide files {n} (md5 checked) -> {D}/guide")
