#!/usr/bin/env python3
"""fetch_toys.py — downloads the toys named in site_toys.txt into a data folder for build_site.py.

usage: python3 fetch_toys.py DATA_DIR      (run after fetch_zenodo.py, which writes DATA_DIR/zen/)

Each toy is an interactive HTML file published in a paper's Zenodo record. This takes it from the
latest version of that record, checks it against Zenodo's md5, and writes DATA_DIR/toys/<record id>__<file name>.
For a toy that other listed papers also publish, it checks that their latest records carry the same bytes.
A toy published inside a zip is named ZIP::path/in/zip.html: the zip is md5-checked against Zenodo and the toy is
written out as DATA_DIR/toys/<record id>__zip__<served name>, exactly the bytes of that zip member."""
import glob, hashlib, json, os, subprocess, sys, time, zipfile

D = sys.argv[1]
os.makedirs(f"{D}/toys", exist_ok=True)
LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_toys.txt")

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
    concept, key, served, *also = line.rstrip("\n").split("\t")
    h = latest[concept]
    zkey, _, inner = key.partition("::")   # "ZIP::path/inside.html" names a toy published inside a zip of the record
    x = next(x for x in h["files"] if x["key"] == zkey)
    fn = f"{D}/toys/{h['id']}__{zkey}"
    if not (os.path.exists(fn) and os.path.getsize(fn) == x["size"]):
        get(x["links"]["self"], fn)
    if "md5:" + hashlib.md5(open(fn, "rb").read()).hexdigest() != x["checksum"]:
        raise SystemExit(f"checksum mismatch {fn}")
    if inner:   # the zip matched Zenodo above; the toy is its member, written out byte for byte
        if also: raise SystemExit(f"{key}: a toy inside a zip is listed under one paper only")
        with zipfile.ZipFile(fn) as z:
            open(f"{D}/toys/{h['id']}__zip__{served}", "wb").write(z.read(inner))
        n += 1
        continue
    for c in also:
        if not any(y["checksum"] == x["checksum"] for y in latest[c]["files"]):
            raise SystemExit(f"{c} is listed as also publishing {key}, but its latest record does not hold the same file")
    n += 1
print(f"toys {n} (md5 checked) -> {D}/toys")
