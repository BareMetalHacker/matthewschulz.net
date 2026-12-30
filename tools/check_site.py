#!/usr/bin/env python3
"""check_site.py — independent checks on the built site: links, Scholar tags, PDF and toy checksums, size, scripts, markers, DOIs."""
import os, re, sys, json, hashlib, glob
from html.parser import HTMLParser
SITE, DATA = sys.argv[1], sys.argv[2]
BASE = "https://matthewschulz.net"
v2c = json.load(open(f"{DATA}/version_to_concept.json"))
concepts = set(v2c.values())
class P(HTMLParser):
    # executable scripts are not allowed, save one pinned below; schema.org data blocks (type application/ld+json) are, and are checked below
    def __init__(s): super().__init__(); s.links=[]; s.meta={}; s.scripts=0; s.text=[]; s.ld=[]; s.in_ld=False; s.js=[]; s.js_src=[]; s.in_js=False
    def handle_starttag(s,t,a):
        a=dict(a)
        if t=="a" and "href" in a: s.links.append(a["href"])
        if t=="link" and "href" in a: s.links.append(a["href"])
        if t=="meta" and "name" in a: s.meta.setdefault(a["name"],[]).append(a.get("content",""))
        if t=="script":
            if a.get("type")=="application/ld+json": s.in_ld=True; s.ld.append("")
            else: s.scripts+=1; s.in_js=True; s.js.append(""); s.js_src.append(a.get("src"))
    def handle_endtag(s,t):
        if t=="script": s.in_ld=False; s.in_js=False
    def handle_data(s,d):
        if s.in_ld: s.ld[-1]+=d
        elif s.in_js: s.js[-1]+=d
        else: s.text.append(d)
problems=[]; ext=set(); pages=glob.glob(f"{SITE}/**/*.html",recursive=True)
# One site page may run a script of its own: the atlas, whose map can be zoomed, moved and turned (Bear asked for it on 26 Dec 2026).
# It is allowed only as one inline script, with no outside source, whose sha256 matches the pin in site_scripts.txt beside this file,
# so any other script, or any change to this one that the pin was not moved for, is still a problem.
_pf=os.path.join(os.path.dirname(os.path.abspath(__file__)),"site_scripts.txt")
PIN={l.split()[0]:l.split()[1] for l in open(_pf,encoding="utf-8") if l.strip() and not l.startswith("#")} if os.path.exists(_pf) else {}
pinned_ok=[]
# Toys are interactive files published in the papers' Zenodo records, served under toys/ exactly as published. They are the
# only pages allowed to run scripts, and only while every byte matches Zenodo; their own text and links are the published ones.
_tm=os.path.join(os.path.dirname(os.path.abspath(sys.argv[3])) if len(sys.argv)>3 else f"{SITE}/..","toy_manifest.json")
toyman=json.load(open(_tm)) if os.path.exists(_tm) else []
TOY={os.path.normpath(f"{SITE}/{e[0]}"):(e[1],e[2],e[3] if len(e)>3 else None) for e in toyman}
# a toy published inside a zip: the zip is checked here against the Zenodo record itself, and the served file against its member
import zipfile
ZEN={(str(h["id"]),x["key"]):x["checksum"] for f in glob.glob(f"{DATA}/zen/name_p*.json") for h in json.load(open(f))["hits"]["hits"] for x in h["files"]}
zip_toys=0
toy_ok=0; toy_scripts=0; toy_markers=0; toy_names_missing=[]
for pg in pages:
    if "/toys/" in pg and not pg.endswith(os.path.normpath(f"{SITE}/toys/index.html")) and os.path.normpath(pg) not in TOY:
        problems.append(f"file under toys/ that is not a listed toy: {pg}")
for f,(size,chk,zi) in TOY.items():
    if not os.path.exists(f): problems.append(f"toy missing {f}"); continue
    same="md5:"+hashlib.md5(open(f,"rb").read()).hexdigest()==chk and os.path.getsize(f)==size
    if same and zi:
        zp=f"{DATA}/toys/{zi['recid']}__{zi['key']}"
        same=(os.path.exists(zp) and "md5:"+hashlib.md5(open(zp,"rb").read()).hexdigest()==ZEN.get((str(zi["recid"]),zi["key"]))
              and zipfile.ZipFile(zp).read(zi["inner"])==open(f,"rb").read())
        zip_toys+=same
    if same: toy_ok+=1
    else: problems.append(f"toy differs from Zenodo {f}")
    # a toy that opens another file by name (as the Loop Atlas tree opens its rooms) needs that file beside it
    for nm in set(re.findall(r"[\"'/]([A-Za-z0-9_\-]+\.html)[\"']",open(f,encoding="utf-8",errors="replace").read())):
        if not os.path.exists(os.path.join(os.path.dirname(f),nm)): toy_names_missing.append((os.path.relpath(f,SITE),nm))
def resolve(page, href):
    href=href.split("#")[0]
    if href.startswith("/"): path=SITE+href
    else: path=os.path.join(os.path.dirname(page),href)
    if path.endswith("/"): path+="index.html"
    return os.path.normpath(path)
marker=re.compile(r"(TODO|TBD|FIXME|\bDRAFT\b|REVIEW COPY|SCAFFOLD|\[stated\]|handover|working note|\bcrate\b|gmail|let me|I will now|as requested)",re.I)
ntag=0; links_total=0; marker_hits=[]; nld=0; nkw=0; guide_markers=0; guide_pages=0
# The Field Guide's pages (field-guide/, built by guide_pages.py) show the guide's own published text inside <main>. Its words are the
# guide's, so marker words there are counted, not checked, as in the toys; the frame around it (version line, links, search page) is ours and is checked.
def _guide_text(pg):
    rel=os.path.relpath(pg,SITE).replace(os.sep,"/")
    if not rel.startswith("field-guide/") or rel=="field-guide/search/index.html": return None
    m=re.search(r"<main>(.*)</main>",open(pg,encoding="utf-8",errors="replace").read(),re.S)
    return m.group(0) if m else None
for pg in sorted(pages):
    _gt=_guide_text(pg)
    _raw=open(pg,encoding="utf-8",errors="replace").read()
    p=P(); p.feed(_raw)
    is_toy=os.path.normpath(pg) in TOY
    if is_toy: toy_scripts+=p.scripts
    elif p.scripts:
        rel=os.path.relpath(pg,SITE).replace(os.sep,"/")
        if rel in PIN and p.scripts==1 and not p.js_src[0] and hashlib.sha256(p.js[0].encode("utf-8")).hexdigest()==PIN[rel]: pinned_ok.append(rel)
        else: problems.append(f"script tag in {pg}" + (" (not the pinned script)" if rel in PIN else ""))
    for h in p.links:
        links_total+=1
        if h.startswith("http"):
            ext.add(h)
            m=re.search(r"doi\.org/(10\.5281/zenodo\.\d+)",h)
            if m and m.group(1) in v2c and m.group(1) not in concepts: problems.append(f"version DOI link {m.group(1)} in {pg}")
        elif h.startswith("mailto:"):
            if not is_toy: problems.append(f"mailto in {pg}")
        else:
            if not os.path.exists(resolve(pg,h)): problems.append(f"broken link {h} in {pg}")
    raw=open(pg,encoding="utf-8",errors="replace").read()
    for d,label in re.findall(r'doi\.org/(10\.5281/zenodo\.\d+)">[^<]*</a><span class="d">([^<]*)</span>',raw):
        if "by the author" in label and d not in concepts: problems.append(f"{d} labelled as the author's own but is not one of the author's records, in {pg}")
        if "by other authors" in label and d in concepts: problems.append(f"{d} labelled as other authors' but is the author's own record, in {pg}")
    txt=" ".join(p.text)
    for m in re.finditer(r"zenodo\.(\d{6,})",txt):
        d=f"10.5281/zenodo.{m.group(1)}"
        if d in v2c and d not in concepts: problems.append(f"version DOI in text {d} {pg}")
    if _gt is not None:   # published guide text: count its marker words, and check only the frame's text
        guide_pages+=1; _gp=P(); _gp.feed(_gt); guide_markers+=len(marker.findall(" ".join(_gp.text)))
        _fp=P(); _fp.feed(_raw.replace(_gt,"")); txt=" ".join(_fp.text)
    for m in marker.finditer(txt):
        if is_toy: toy_markers+=1; continue
        marker_hits.append((os.path.relpath(pg,SITE), m.group(0), txt[max(0,m.start()-60):m.end()+60].replace("\n"," ")))
    if "/papers/" in pg and not pg.endswith("papers/index.html"):
        ntag+=1
        for req in ["citation_title","citation_author","citation_publication_date"]:
            if req not in p.meta: problems.append(f"missing {req} in {pg}")
        if len(p.ld)!=1: problems.append(f"expected one schema.org block, found {len(p.ld)} in {pg}")
        else:
            try:
                j=json.loads(p.ld[0]); nld+=1
                if j.get("@type")!="ScholarlyArticle": problems.append(f"schema.org type {j.get('@type')} in {pg}")
                if j.get("keywords",[])!=p.meta.get("citation_keywords",[]): problems.append(f"schema.org keywords differ from Scholar keywords in {pg}")
                nkw+=len(j.get("keywords",[]))
                if j.get("keywords") and not all(k in " ".join(p.text) for k in j["keywords"]): problems.append(f"a keyword is not visible as page text in {pg}")
            except Exception as e: problems.append(f"schema.org block does not parse in {pg}: {e}")
        if not re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}",p.meta.get("citation_publication_date",[""])[0]): problems.append(f"bad date {pg}")
        pdfu=p.meta.get("citation_pdf_url")
        if pdfu:
            u=pdfu[0]; page_url=BASE+"/"+os.path.relpath(os.path.dirname(pg),SITE)+"/"
            if not u.startswith(page_url) or "/" in u[len(page_url):]: problems.append(f"pdf_url not in same dir {pg}")
            f=os.path.join(os.path.dirname(pg),u[len(page_url):])
            if not os.path.exists(f): problems.append(f"pdf missing {f}")
# PDFs vs Zenodo md5
man=json.load(open(sys.argv[3] if len(sys.argv)>3 else f"{SITE}/../pdf_manifest.json")); md5_ok=0; big=[]
for slug,name,size,chk in man:
    f=f"{SITE}/papers/{slug}/{name}"
    h=hashlib.md5(open(f,"rb").read()).hexdigest()
    if "md5:"+h==chk and os.path.getsize(f)==size: md5_ok+=1
    else: problems.append(f"checksum mismatch {f}")
    if size>5_000_000: big.append((slug,name,size))
# reachability: home -> papers -> each paper
home=P(); home.feed(open(f"{SITE}/index.html").read())
lst=P(); lst.feed(open(f"{SITE}/papers/index.html").read())
paper_pages={os.path.normpath(x) for x in pages if "/papers/" in x and not x.endswith("papers/index.html")}
home_to_list=os.path.normpath(f"{SITE}/papers/index.html") in {resolve(f"{SITE}/index.html",h) for h in home.links if not h.startswith("http")}
listed={resolve(f"{SITE}/papers/index.html",h) for h in lst.links if not h.startswith("http")}
print("html pages",len(pages),"| paper pages",ntag,"| links checked",links_total,"| external links",len(ext))
print("schema.org blocks parsed:",nld,"| keywords carried (visible, Scholar tags and schema.org agree):",nkw)
print("pdfs matching Zenodo md5 and size:",md5_ok,"of",len(man),"| over 5 MB:",big)
print("home links to papers page:", home_to_list, "| paper pages linked from papers page:",len(paper_pages & listed),"of",len(paper_pages),"| unlisted:",sorted(paper_pages-listed))
rob=open(f"{SITE}/robots.txt").read(); print("robots.txt:",repr(rob))
sm=open(f"{SITE}/sitemap.xml").read(); print("sitemap urls:",sm.count("<loc>"))
shelf=P(); shelf.feed(open(f"{SITE}/toys/index.html").read()) if os.path.exists(f"{SITE}/toys/index.html") else None
on_shelf={resolve(f"{SITE}/toys/index.html",h) for h in shelf.links if not h.startswith("http")} if shelf else set()
print("toys matching Zenodo md5 and size:",toy_ok,"of",len(TOY),"(of them inside a zip checked against its record:",zip_toys,")","| on the toy shelf:",len(set(TOY)&on_shelf),"of",len(TOY),"| script tags, all inside toys:",toy_scripts)
print("names a toy opens that are not beside it:",len(toy_names_missing),toy_names_missing[:8],"| marker words inside published toys (not checked):",toy_markers)
if set(TOY)-on_shelf: problems.append(f"toys not on the shelf: {sorted(set(TOY)-on_shelf)}")
print("site pages running their own pinned script:",pinned_ok,"of pins",sorted(PIN))
print("field guide pages:",guide_pages,"| marker words inside the guide's own published text (not checked):",guide_markers)
print("PROBLEMS:",len(problems)); [print("  ",x) for x in problems]
print("MARKER HITS:",len(marker_hits)); [print("  ",x) for x in marker_hits]
