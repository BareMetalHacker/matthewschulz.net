#!/usr/bin/env python3
"""build_site.py — builds the static site for matthewschulz.net from Zenodo API records.
Inputs (in DATA dir): zen/name_p*.json (latest versions), versions.json (first-published dates),
version_to_concept.json, main_pdfs.json, pdfs/<recid>.pdf.  Output: SITE dir."""
import json, glob, csv, re, os, sys, shutil, html, hashlib, math, random, collections, zipfile, subprocess, datetime as dt
from html.parser import HTMLParser

DATA, SITE = sys.argv[1], sys.argv[2]
BASE = "https://matthewschulz.net"
ORCID = "0009-0000-0956-5743"
AUTHOR_DISPLAY = 'Matthew “Bear” Schulz'
AUTHOR_META = "Schulz, Matthew"
BUILD_DATE = sys.argv[3] if len(sys.argv) > 3 else dt.date.today().isoformat()

recs = {}
for f in sorted(glob.glob(f"{DATA}/zen/name_p*.json")):
    for h in json.load(open(f))["hits"]["hits"]:
        recs[h["id"]] = h
rows = list(csv.DictReader(open(f"{DATA}/records_68.csv")))
vers = {o["n"]: o for o in json.load(open(f"{DATA}/versions.json"))}
v2c = json.load(open(f"{DATA}/version_to_concept.json"))
mainpdf = {r[0]: r for r in json.load(open(f"{DATA}/main_pdfs.json"))}

# Records are singled out by concept DOI (zenodo record number), never by position in the list.
ERRATUM_C, ERRATUM_TARGET_C = "21845073", "21449569"   # erratum folds onto the Integer Forest page
BUNDLE_C = set()                                       # records with no single paper PDF (none since Dec 2026: Comparative Biosonar and Trust in the Dark each gained a Complete Edition PDF)
# The site lists exactly the papers named in site_papers.txt, which follows the author's ORCID works list.
_listfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_papers.txt")
SHOWN_C = [l.split()[0].split(".")[-1] for l in open(_listfile, encoding="utf-8") if l.strip() and not l.startswith("#")]
_n_of = {r["concept"].split(".")[-1]: i for i, r in enumerate(rows, 1)}
assert len(set(SHOWN_C)) == len(SHOWN_C), "a paper is listed twice in site_papers.txt"
assert all(c in _n_of for c in set(SHOWN_C) | BUNDLE_C | {ERRATUM_C, ERRATUM_TARGET_C}), "a listed paper is not in the Zenodo data"
# One plain line per paper page (site_plain_lines.txt), in a stranger's search words: the opening words of the
# sentence under the heading, a short title for the page's title line, and the line itself.
_plainfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_plain_lines.txt")
PLAIN = {}
for _l in open(_plainfile, encoding="utf-8"):
    if not _l.strip() or _l.startswith("#"): continue
    _doi, _frame, _short, _line = _l.rstrip("\n").split("\t")
    assert _doi not in PLAIN, f"{_doi} has two plain lines in site_plain_lines.txt"
    PLAIN[_doi] = (_frame, _short, _line)
assert [d.split(".")[-1] for d in PLAIN] == SHOWN_C, "site_plain_lines.txt must list the same papers as site_papers.txt, in the same order"
ERRATUM_N, ERRATUM_TARGET_N = _n_of[ERRATUM_C], _n_of[ERRATUM_TARGET_C]
BUNDLE_N = {_n_of[c] for c in BUNDLE_C}
SHOWN = {_n_of[c] for c in SHOWN_C}


# ---------- abstract sanitiser: keep p, br, em, strong, h2->h3, sub, sup, a(href) ----------
class San(HTMLParser):
    OK = {"p", "br", "em", "strong", "i", "b", "sub", "sup", "ul", "ol", "li"}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.out = []
    def handle_starttag(self, t, a):
        if t in self.OK: self.out.append("<br>" if t == "br" else f"<{t}>")
        elif t == "h2": self.out.append("<p><strong>")
        elif t == "a":
            href = dict(a).get("href", "")
            self.out.append(f'<a href="{html.escape(href)}">' if href.startswith("http") else "<a>")
    def handle_endtag(self, t):
        if t in self.OK and t != "br": self.out.append(f"</{t}>")
        elif t == "h2": self.out.append("</strong></p>")
        elif t == "a": self.out.append("</a>")
    def handle_data(self, d): self.out.append(html.escape(d, quote=False))
def sanitise(s):
    p = San(); p.feed(s); p.close()
    t = "".join(p.out).strip()
    t = re.sub(r"(<br>\s*){2,}", "</p><p>", t)
    t = re.sub(r"<p>\s*</p>", "", t)
    return t
def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

LANG_BY_ZENODO = {"eng": "en", "ell": "el"}   # a record in another language needs its code added here
def la(p):
    """lang attribute for text in the paper's own language; the site's frame stays English."""
    return "" if p["lang"] == "en" else f' lang="{p["lang"]}"'

def slugify(title):
    t = re.split(r"\s[-—–:]\s|:\s", title)[0]
    t = t.replace("’", "").replace("'", "")
    t = re.sub(r"[^A-Za-z0-9]+", "-", t.lower()).strip("-")
    words = [w for w in t.split("-") if w]
    return "-".join(words[:7])

def nice_date(s):
    d = dt.date.fromisoformat(s); return f"{d.day} {d.strftime('%B')} {d.year}"
# Where a paper's own text numbers its version differently from Zenodo's count, both are shown, so a reader holding
# the PDF is not puzzled. Read from the first pages of each multi-version paper's PDF, 29 Dec 2026: the Field Guide's latest PDF
# says Version 7 where Zenodo counts 6. (Working-draft numbers on a title page are not versions and are not listed.)
OWN_VERSION_BY_CONCEPT = {"10.5281/zenodo.21811588": ("book", 7)}
def version_label(p):
    own = OWN_VERSION_BY_CONCEPT.get(p["concept"])
    return f'version {p["nver"]}' + (f' on Zenodo, version {own[1]} in the {own[0]}' if own else '')
def list_dates(p):
    # first-published date, and for a paper with a newer version on Zenodo, that version's number and date, as on its own page
    d = nice_date(p["first"])
    if p["latest"] != p["first"] and p["nver"] > 1:
        d += f' · {version_label(p)}, {nice_date(p["latest"])}'
    return d

def meta_date(s):
    d = dt.date.fromisoformat(s); return f"{d.year}/{d.month}/{d.day}"
def mb(n): return f"{n/1e6:.2f} MB"

# ---------- assemble paper list ----------
papers = []
for n, r in enumerate(rows, 1):
    if n not in SHOWN or n == ERRATUM_N: continue
    h = recs[int(r["id"])]; m = h["metadata"]
    papers.append(dict(n=n, recid=r["id"], concept=h["conceptdoi"], title=m["title"].strip(),
        # a newer version that keeps an older publication date than the first version's is dated by when it was made
        first=vers[n]["first_pubdate"], latest=(m["publication_date"] if m["publication_date"] >= vers[n]["first_pubdate"] else h["created"][:10]),
        nver=vers[n]["nver"],
        abstract=sanitise(m.get("description", "")), abstract_plain=plain(m.get("description", "")),
        keywords=m.get("keywords", []), related=m.get("related_identifiers", []),
        zenodo_url=f"https://doi.org/{h['conceptdoi']}", bundle=n in BUNDLE_N,
        lang=LANG_BY_ZENODO.get(m.get("language") or "eng", "en"),
        files=h["files"]))
# Permanent URLs: GitHub Pages cannot send 301 redirects, so these names are fixed once indexed.
SLUG_BY_CONCEPT = {"20502057": "comparative-biosonar", "20587337": "topological-winding-memory",
    "21331651": "reading-the-sky-through-loops", "21351574": "linking-number-heredity", "21367632": "bifrost-memory-bridge",
    "21448986": "walking-the-loop", "21815319": "nucleic-acid-backbones", "21845002": "twelve-answers-problem",
    "21857701": "memory-by-subtraction", "21449569": "integer-forest-loop-walk", "22105828": "two-checks-moving-environment",
    "22652934": "auditory-pathway-data-channel", "21811588": "loop-walking-field-guide", "22908909": "jellyfish-holonomist-of-the-sea",
    "24100980": "loop-atlas-record", "24126137": "loop-walking-field-guide-readers-edition",
    "24128369": "holonomic-sheep-unabridged", "24128765": "holonomic-sheep-selected-works-volume-1",
    "25575044": "skys-leftover-in-bronze-and-silk-greek"}
SLUG_OVERRIDE = {_n_of[c]: s for c, s in SLUG_BY_CONCEPT.items()}
slugs = {}
for p in papers:
    s = SLUG_OVERRIDE.get(p["n"]) or re.sub(r"^(the|a)-", "", slugify(p["title"]))
    assert s not in slugs.values(), s
    slugs[p["n"]] = s; p["slug"] = s
by_concept = {p["concept"]: p for p in papers}
err_rec = recs[int(rows[ERRATUM_N - 1]["id"])]
mainpdf_err = next(r[0] for r in mainpdf.values() if r[0] == rows[ERRATUM_N - 1]["id"] or r[0] == str(err_rec["id"]))
erratum = dict(concept=err_rec["conceptdoi"], title=err_rec["metadata"]["title"],
               first=vers[ERRATUM_N]["first_pubdate"], abstract=sanitise(err_rec["metadata"]["description"]),
               files=err_rec["files"])

CSS = """:root{--ink:#1d1d1b;--soft:#5b5b57;--line:#d9d6cf;--bg:#fbfaf7;--accent:#2a5d8f;--note:#f3efe4}
@media (prefers-color-scheme:dark){:root{--ink:#e9e6df;--soft:#a9a59c;--line:#3a3934;--bg:#181816;--accent:#8db8e3;--note:#24231f}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 Georgia,"Times New Roman",serif}
.wrap{max-width:46rem;margin:0 auto;padding:1.25rem 1rem 3rem}
header.site{border-bottom:1px solid var(--line);margin-bottom:1.5rem;padding-bottom:.6rem;display:flex;flex-wrap:wrap;gap:.3rem 1.2rem;align-items:baseline}
header.site .name{font-weight:bold;color:var(--ink);text-decoration:none;font-size:1.05rem}
header.site nav a{margin-right:1rem}
a{color:var(--accent)}h1{font-size:1.6rem;line-height:1.25;margin:.2rem 0 .6rem}
h2{font-size:1.15rem;margin:1.8rem 0 .5rem}
.byline{font-size:1.05rem;margin:0 0 .3rem}.meta{color:var(--soft);font-size:.92rem;margin:.15rem 0}
.status{display:inline-block;font:600 .78rem/1.4 system-ui,sans-serif;letter-spacing:.02em;border:1px solid var(--line);border-radius:3px;padding:.05rem .45rem;color:var(--soft)}
.actions{margin:1rem 0;display:flex;flex-wrap:wrap;gap:.6rem}
.actions a{font:600 .92rem/1 system-ui,sans-serif;text-decoration:none;border:1px solid var(--accent);border-radius:4px;padding:.55rem .8rem}
.actions a.primary{background:var(--accent);color:var(--bg)}
.box{background:var(--note);border-left:3px solid var(--accent);padding:.6rem .9rem;margin:1.2rem 0;font-size:.95rem}
.abstract p{margin:.6rem 0}
ul.list{list-style:none;padding:0;margin:0}ul.list li{padding:.7rem 0;border-bottom:1px solid var(--line)}
ul.list .d{display:block;color:var(--soft);font-size:.85rem;font-family:system-ui,sans-serif}
ul.list .try{display:block;color:var(--soft);font-size:.9rem;margin-top:.2rem}
ul.list .s{display:block;font-size:.95rem;margin:.2rem 0 .1rem}
.keywords{color:var(--soft);font-size:.95rem}
.cite{font-size:.9rem;color:var(--soft);word-break:break-word}
footer{border-top:1px solid var(--line);margin-top:2.5rem;padding-top:.8rem;color:var(--soft);font-size:.85rem}
"""

def head(title, desc, canonical, extra="", root=""):
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc[:300])}">
<link rel="canonical" href="{canonical}">
<link rel="stylesheet" href="{root}style.css">
{extra}</head><body><div class="wrap">
<header class="site"><a class="name" href="{root or './'}">{AUTHOR_DISPLAY}</a>
<nav><a href="{root}papers/">Papers</a><a href="{root}atlas/">Atlas</a><a href="{root}toys/">Toys</a><a href="{root}field-guide/">Field Guide</a><a href="{root}how-we-work/">How we work</a><a href="https://orcid.org/{ORCID}">ORCID</a></nav></header>
"""
FOOT = f"""<footer>Preprints from an independent, part-time research team, free to the world under CC BY 4.0.
None of this work has been peer reviewed, and each paper's literature search is limited; each paper says so and lists its own limits.
Corrections are shown on the page of the paper they correct.</footer>
</div></body></html>
"""

def keywords_html(p):
    """Every keyword from the Zenodo record, as text a reader (and a search engine) can see."""
    if not p["keywords"]: return ""
    return f'<h2 id="keywords">Keywords</h2>\n<p class="keywords"{la(p)}>' + " · ".join(html.escape(k) for k in p["keywords"]) + "</p>"

# The papers-list line for a record whose Zenodo description has no descriptive sentence (only a version note
# and keywords); taken from the description's own words. Replace once that description is rewritten on Zenodo.
LEAD_BY_CONCEPT = {"10.5281/zenodo.21798310": "Companion to Taking a Loop Walk Through the Integer Forest."}

def lead(text, title, limit=240):
    """One line for the papers list: the abstract's opening sentence, skipping a leading label ("Abstract",
    "Description"), a sentence that only restates the title, an author line, a version note or a preprint-status notice; cut at a word if long."""
    t = re.sub(r"\S+@\S+\s*", "", text)   # an author-block email address is never a description
    t = re.sub(r"^\s*(abstract|description(\s*/\s*abstract)?|what it is)\s*[.:—–-]?\s+", "", t, flags=re.I)
    for _ in range(8):
        m = re.match(r"(.+?(?<!\s[A-Z])[.!?])\s+", t + " ")
        if not m or m.end() >= len(t): break
        first = m.group(1)
        if re.search(r"not peer|^preprint|perspective preprint|^matthew|schulz|orcid|independent researcher|^v(ersion)?\s?\d+(\.\d+)*\b", first, re.I) or first.lower().startswith(title.lower()[:25]):
            t = t[m.end():]
        else:
            break
    m = re.search(r"^(.{40,}?(?<!\s[A-Z])[.!?])\s", t + " ")
    s = m.group(1) if m else t
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0].rstrip(",;:—–- ") + "…"
    return s

def jsonld(p, url, pdf_url):
    """schema.org ScholarlyArticle block: the same facts as the Scholar tags, in the form general search engines read."""
    d = {"@context": "https://schema.org", "@type": "ScholarlyArticle",
         "name": p["title"], "headline": p["title"], "url": url, "sameAs": f"https://doi.org/{p['concept']}",
         "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": p["concept"]},
         "author": {"@type": "Person", "name": "Matthew Schulz", "alternateName": "Bear",
                    "identifier": f"https://orcid.org/{ORCID}", "sameAs": f"https://orcid.org/{ORCID}"},
         "datePublished": p["first"], "dateModified": p["latest"], "inLanguage": p["lang"],
         "license": "https://creativecommons.org/licenses/by/4.0/", "isAccessibleForFree": True,
         "publisher": {"@type": "Organization", "name": "Zenodo"},
         "keywords": p["keywords"], "abstract": p["abstract_plain"]}
    if pdf_url:
        d["encoding"] = {"@type": "MediaObject", "contentUrl": pdf_url, "encodingFormat": "application/pdf"}
    body = json.dumps(d, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{body}\n</script>'

def related_links(p):
    seen, out = set(), []
    for x in p["related"]:
        if x.get("scheme") != "doi": continue
        ident = x["identifier"].lower()
        if not ident.startswith("10.5281/zenodo"): continue
        c = v2c.get(ident, ident)
        if c == p["concept"] or c in seen: continue
        seen.add(c)
        if c in by_concept:
            q = by_concept[c]; out.append(f'<li><a href="../{q["slug"]}/"{la(q)}>{html.escape(q["title"])}</a><span class="d">{list_dates(q)}</span></li>')
        elif c == erratum["concept"]:
            continue
        else:
            # only the author's own records (every version DOI fetch_zenodo found maps to one) carry the author label
            label = "another record by the author on Zenodo" if c in set(v2c.values()) else "a record by other authors on Zenodo"
            out.append(f'<li><a href="https://doi.org/{c}">doi.org/{c}</a><span class="d">{label}</span></li>')
    return out


# ---------- the atlas: families (site_families.txt) and each paper's nearest papers by shared keywords ----------
_famfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_families.txt")
FAMILIES, FAM_OF = [], {}
for _l in open(_famfile, encoding="utf-8"):
    if not _l.strip() or _l.startswith("#"): continue
    _a, _b = _l.rstrip("\n").split("\t")[:2]
    if _a == "family": FAMILIES.append(_b)
    else:
        assert _a not in FAM_OF, f"{_a} is placed twice in site_families.txt"; FAM_OF[_a] = FAMILIES.index(_b)
assert sorted(FAM_OF) == sorted(p["concept"] for p in papers), "site_families.txt must place every listed paper exactly once"
TWIN_OF = {"10.5281/zenodo.25575044": "10.5281/zenodo.25551470"}   # a translated edition is matched on its original's keywords
def _tkey(k): return re.sub(r"[\s\-\u2013\u2014_]+", "", k.strip().lower().rstrip(".,;:"))   # spelling twins (spaces, hyphens, dashes, a stray comma) are one keyword
_RAW = sorted({_tkey(k) for p in papers for k in by_concept[TWIN_OF.get(p["concept"], p["concept"])]["keywords"]})
# a plural is the same keyword as its singular whenever some paper carries the singular ("topological invariants" joins
# "topological invariant", "near misses" joins "near miss"); a plural no paper carries in the singular is left as it is
PLURAL_OF = {k: (k[:-1] if k[:-1] in _RAW else k[:-2]) for k in _RAW
             if (k.endswith("s") and k[:-1] in _RAW) or (k.endswith("es") and k[:-2] in _RAW)}
_synfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_synonyms.txt")
SYNONYM_OF = {}   # each word of a group in site_synonyms.txt points at the group's first word
for _l in open(_synfile, encoding="utf-8"):
    if not _l.strip() or _l.startswith("#"): continue
    _g = [PLURAL_OF.get(_tkey(w), _tkey(w)) for w in _l.rstrip("\n").split("\t") if w.strip()]
    for _w in _g[1:]:
        assert _w not in SYNONYM_OF and _w != _g[0], f"{_w} is in two synonym groups"; SYNONYM_OF[_w] = _g[0]
def _fkey(k): t = _tkey(k); t = PLURAL_OF.get(t, t); return SYNONYM_OF.get(t, t)
TAGS, _disp = {}, collections.defaultdict(collections.Counter)
for p in papers:
    src = by_concept[TWIN_OF.get(p["concept"], p["concept"])]
    TAGS[p["concept"]] = {_fkey(k) for k in src["keywords"]}
    for k in src["keywords"]: _disp[_fkey(k)][k.strip()] += 1
print("atlas: plurals joined to their singulars:", len(PLURAL_OF), "|", "; ".join(f"{k} -> {v}" for k, v in sorted(PLURAL_OF.items())))
print("atlas: synonyms joined (site_synonyms.txt):", len(SYNONYM_OF), "|", "; ".join(f"{k} -> {v}" for k, v in sorted(SYNONYM_OF.items())))
TAGNAME = {k: sorted(v.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for k, v in _disp.items()}
DF = collections.Counter(k for c in TAGS for k in TAGS[c])
IDF = {k: math.log(len(papers) / n) for k, n in DF.items()}   # a keyword few papers share weighs more than a common one
# sets are always walked in sorted order, so the same data builds the same bytes whatever Python's hash seed
def _w(a, b): return sum(IDF[k] for k in sorted(TAGS[a] & TAGS[b]))
SHARED = sorted((k for k in DF if DF[k] >= 2), key=lambda k: (-DF[k], TAGNAME[k].lower()))   # keywords two or more papers carry
KID = {k: f"k{n}" for n, k in enumerate(SHARED)}   # each one's anchor on the atlas page
NEIGH = {c: sorted((x for x in TAGS if x != c and _w(c, x) > 0), key=lambda x: (-_w(c, x), by_concept[x]["slug"])) for c in TAGS}
# ---------- threads (site_threads.txt): lessons the field guide names, found in each paper's own text, not its keywords ----------
_thfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_threads.txt")
THREADS = []
for _l in open(_thfile, encoding="utf-8"):
    if not _l.strip() or _l.startswith("#"): continue
    _id, _name, _src, _min, _plain, *_pats = _l.rstrip("\n").split("\t")
    assert re.fullmatch(r"[a-z0-9\-]+", _id) and _pats, f"{_id}: a thread needs a plain id and at least one name"
    THREADS.append(dict(id=_id, name=_name, source=_src, at_least=int(_min), names=_plain, pats=[re.compile(x.lstrip("+"), re.I) for x in _pats],
                        must=[re.compile(x[1:], re.I) for x in _pats if x.startswith("+")]))
_texts = {}
def _text_of(c):   # the text of the paper's own PDF; a translated edition is read through its original, as it is for keywords
    c = TWIN_OF.get(c, c)
    if c not in _texts:
        p = by_concept[c]
        _texts[c] = "" if p["bundle"] else subprocess.run(["pdftotext", "-q", f"{DATA}/pdfs/{mainpdf[p['recid']][0]}.pdf", "-"],
                                                          capture_output=True, text=True, check=True).stdout
    return _texts[c]
THREAD_N = {}   # (thread id, paper's concept DOI) -> how many times the paper's text uses the thread's names, for papers placed on it
for _th in THREADS:
    for _p in papers:
        _n = sum(len(x.findall(_text_of(_p["concept"]))) for x in _th["pats"])
        if _n >= _th["at_least"] and (not _th["must"] or any(x.search(_text_of(_p["concept"])) for x in _th["must"])):
            THREAD_N[(_th["id"], _p["concept"])] = _n
    print(f"threads: {_th['name']}: {sum(1 for k in THREAD_N if k[0] == _th['id'])} papers use its names {_th['at_least']} or more times")
FG_SLUG = "loop-walking-field-guide"
def threads_html(p):
    on = [(th, THREAD_N[(th["id"], p["concept"])]) for th in THREADS if (th["id"], p["concept"]) in THREAD_N]
    if not on: return ""
    items = "".join(f'<li><a href="../../atlas/#th-{th["id"]}">{html.escape(th["name"])}</a><span class="d">its names appear {n} times in this paper&#8217;s text</span></li>' for th, n in on)
    return (f'<h2 id="threads">Threads from the field guide</h2><p>Lessons that <a href="../{FG_SLUG}/"><em>Loop Walking</em></a>, the field guide to this work, '
            f'names, found in this paper&#8217;s own text rather than its keywords: the paper is placed on a thread because its text uses the thread&#8217;s names often.</p><ul class="list">{items}</ul>\n')
TWINS_OF = collections.defaultdict(list)
for _g, _e in TWIN_OF.items(): TWINS_OF[_e].append(_g)
def _orig(c): return TWIN_OF.get(c, c)
def neighbours_html(p):
    c, out, seen = p["concept"], [], {_orig(p["concept"])}
    for x in NEIGH[c]:
        if len(out) == 4: break
        x = _orig(x)   # a translated edition and its original count as one neighbour, shown by the original
        if x in seen: continue
        seen.add(x)
        q = by_concept[x]; ks = sorted(TAGS[c] & TAGS[x], key=lambda k: (-IDF[k], k))[:3]
        also = "".join(f' · <a href="../{by_concept[g]["slug"]}/">also in {"Greek" if by_concept[g]["lang"] == "el" else by_concept[g]["lang"]}</a>' for g in TWINS_OF.get(x, []))
        out.append(f'<li><a href="../{q["slug"]}/"{la(q)}>{html.escape(q["title"])}</a>{also}<span class="d">Shared keywords: {html.escape(", ".join(TAGNAME[k] for k in ks))}</span></li>')
    if not out: return ""
    return ('<h2>Nearest papers by shared keywords</h2><ul class="list">' + "".join(out) +
            '</ul><p class="meta">See every paper placed this way in <a href="../../atlas/">the atlas of the papers</a>.</p>')

# ---------- the toys (site_toys.txt): interactive files published in the papers' Zenodo records, served exactly as published ----------
_toyfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_toys.txt")
TOYS = []
for _l in open(_toyfile, encoding="utf-8"):
    if not _l.strip() or _l.startswith("#"): continue
    _c, _key, _served, *_also = _l.rstrip("\n").split("\t")
    assert _c in by_concept and all(a in by_concept for a in _also), f"{_key}: a toy's paper is not listed on the site"
    assert re.fullmatch(r"[A-Za-z0-9_.\-]+\.html", _served), f"{_served}: a toy is served under a name with no spaces or brackets"
    _p = by_concept[_c]
    _zkey, _, _inner = _key.partition("::")   # "ZIP::path/inside.html": a toy published inside a zip of the paper's record
    _x = next(x for x in _p["files"] if x["key"] == _zkey)
    _zip = None
    if _inner:   # the zip is checked against Zenodo, and the toy must be exactly its member's bytes
        _zsrc = f"{DATA}/toys/{_p['recid']}__{_zkey}"
        assert "md5:" + hashlib.md5(open(_zsrc, "rb").read()).hexdigest() == _x["checksum"], f"{_zsrc} differs from Zenodo"
        assert not _also, f"{_key}: a toy inside a zip is listed under one paper only"
        with zipfile.ZipFile(_zsrc) as _z: _b = _z.read(_inner)
        _src = f"{DATA}/toys/{_p['recid']}__zip__{_served}"
        assert open(_src, "rb").read() == _b, f"{_src} is not the zip member {_inner}"
        _size, _chk, _zip = len(_b), "md5:" + hashlib.md5(_b).hexdigest(), dict(key=_zkey, inner=_inner, recid=_p["recid"])
    else:
        _src = f"{DATA}/toys/{_p['recid']}__{_key}"
        assert "md5:" + hashlib.md5(open(_src, "rb").read()).hexdigest() == _x["checksum"], f"{_src} differs from Zenodo"
        _size, _chk = _x["size"], _x["checksum"]
    for _a in _also:
        assert any(y["checksum"] == _x["checksum"] for y in by_concept[_a]["files"]), f"{_a} does not publish the same {_key}"
    _t = re.search(r"<title[^>]*>(.*?)</title>", open(_src, encoding="utf-8", errors="replace").read(), re.S | re.I)
    TOYS.append(dict(paper=_p, key=_key, name=_served, also=[by_concept[a] for a in _also], size=_size, checksum=_chk, zip=_zip,
                     src=_src, title=plain(_t.group(1)) if _t else _served, path=f"toys/{_p['slug']}/{_served}"))
assert len({t["path"] for t in TOYS}) == len(TOYS), "two toys are served under one name"
# What to try with each toy (toy_tries.tsv): one plain line per toy, written after reading the toy's file whole; the path is where it is served
TRY = {}
_tryfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "toy_tries.tsv")
for _l in (open(_tryfile, encoding="utf-8") if os.path.isfile(_tryfile) else []):
    if not _l.strip() or _l.startswith("#"): continue
    _tp, _tl = _l.rstrip("\n").split("\t")
    assert any(t["path"] == _tp for t in TOYS), f"toy_tries.tsv: no toy is served at {_tp}"
    assert _tp not in TRY, f"toy_tries.tsv: {_tp} has two lines"
    TRY[_tp] = _tl
def try_html(t): return f'<span class="try">What to try: <span{la(t["paper"])}>{html.escape(TRY[t["path"]])}</span></span>' if t["path"] in TRY else ""   # the frame stays English; the line is marked in its paper's language
TOYS_OF = collections.defaultdict(list)   # every listed paper whose record publishes the toy
for t in TOYS:
    for q in [t["paper"]] + t["also"]: TOYS_OF[q["concept"]].append(t)
def size_txt(n): return mb(n) if n >= 1e6 else f"{n / 1e3:.0f} kB"
def toys_html(p):
    """The paper page's list of the toys published with it, linked to where they run on this site."""
    if p["concept"] not in TOYS_OF: return ""
    items = []
    for t in TOYS_OF[p["concept"]]:
        others = [q for q in [t["paper"]] + t["also"] if q is not p]
        also = "".join(f' · also published with <a href="../{q["slug"]}/"{la(q)}>{html.escape(q["title"])}</a>' for q in others)
        items.append(f'<li><a href="../../{t["path"]}"{la(t["paper"])}>{html.escape(t["title"])}</a><span class="d">{size_txt(t["size"])}{also}</span>{try_html(t)}</li>')
    return ('<h2>Toys you can open</h2><p>Interactive toys published with this paper, to open in your browser, exactly as they are on Zenodo.</p>'
            f'<ul class="list">{"".join(items)}</ul><p class="meta">Every toy, filed by paper, family and keyword, is on <a href="../../toys/">the toy shelf</a>.</p>')

# ---------- summaries (tools/summaries/<page name>.md): each paper told in our own words, from a whole read of its latest version ----------
# The file's first line names the record and version it summarises; a summary of an older version is still shown, and says so.
# A summary of the latest record must give that record's version as Zenodo counts it (the paper's nver), or the build stops.
SUMDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summaries")
def md_inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return re.sub(r"\[([^\]]+)\]\(([^)\s\"]+)\)", r'<a href="\2">\1</a>', t)
SUMMARY, STALE = {}, []
for _fn in sorted(os.listdir(SUMDIR)) if os.path.isdir(SUMDIR) else []:
    if not _fn.endswith(".md"): continue
    _t = open(os.path.join(SUMDIR, _fn), encoding="utf-8").read()
    # The marker also names the md5 of the PDF the summary was read from. Zenodo can take a corrected copy into the same version
    # (Latching a Lock's, 29 December 2026), which leaves the version count alone, so the build compares the PDF itself.
    _m = re.match(r"<!-- summarises record (\d+), version (\d+)(?:, pdf md5 ([0-9a-f]{32}))?, read whole on (\d{4}-\d\d-\d\d) -->\n", _t)
    assert _m, f"{_fn}: first line must name the record, version, PDF md5 and date of the read"
    _p = next((q for q in papers if q["slug"] == _fn[:-3]), None)
    assert _p, f"{_fn}: no paper on the site has this page name"
    SUMMARY[_p["slug"]] = (int(_m.group(1)), int(_m.group(2)), [x.strip() for x in _t[_m.end():].split("\n\n") if x.strip()])
    if int(_m.group(1)) != int(_p["recid"]): STALE.append(_p["slug"])
    else:
        assert int(_m.group(2)) == int(_p["nver"]), f"{_fn}: summarises the latest record, which is version {_p['nver']} on Zenodo, but its first line says version {_m.group(2)}"
        if not _p["bundle"]:
            _zmd5 = next(x["checksum"] for x in _p["files"] if x["key"] == mainpdf[_p["recid"]][1]).split(":", 1)[1]
            assert _m.group(3), f"{_fn}: summarises the latest record, so its first line must give the md5 of the PDF it read (Zenodo's is {_zmd5})"
            assert _m.group(3) == _zmd5, f"{_fn}: the record's PDF is now md5 {_zmd5}, not the copy this summary read (md5 {_m.group(3)}); read the new copy and update the summary"
def summary_html(p):
    if p["slug"] not in SUMMARY: return ""
    rec, ver, paras = SUMMARY[p["slug"]]
    # Zenodo's version count can differ from the version a paper names itself (the Field Guide's Zenodo version 6 is its version 7), so the page names no number.
    note = ("Our summary of this version, written after reading it whole." if rec == int(p["recid"]) else
            "Our summary of an earlier version, written after reading it whole; a newer version has been published since.")
    return ('<h2>What this paper does</h2><div class="summary">' + "".join(f"<p{la(p)}>{md_inline(x)}</p>" for x in paras)
            + f'<p class="meta">{note} The abstract below is the paper\'s own.</p></div>')
def summary_lead(p):
    """The summary's first sentence, for the page's description in search results."""
    if p["slug"] not in SUMMARY: return None
    first = re.sub(r"\*+", "", re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", SUMMARY[p["slug"]][2][0]))
    return re.split(r"(?<=[.!?])\s", first, maxsplit=1)[0]

# ---------- notes (tools/notes/<name>.md): Bear's own introductions to a paper, shown under "A note from Bear" after our summary ----------
# The file's first line names the page or pages it goes on; a page has at most one note.
NOTEDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes")
NOTES = {}
for _fn in sorted(os.listdir(NOTEDIR)) if os.path.isdir(NOTEDIR) else []:
    if not _fn.endswith(".md"): continue
    _t = open(os.path.join(NOTEDIR, _fn), encoding="utf-8").read()
    _m = re.match(r"<!-- note for: ([a-z0-9-]+(?:, [a-z0-9-]+)*) -->\n", _t)
    assert _m, f"notes/{_fn}: first line must name the pages it goes on"
    for _s in _m.group(1).split(", "):
        assert any(q["slug"] == _s for q in papers), f"notes/{_fn}: no paper on the site has the page name {_s}"
        assert _s not in NOTES, f"notes/{_fn}: the page {_s} already has a note"
        NOTES[_s] = [x.strip() for x in _t[_m.end():].split("\n\n") if x.strip()]
def note_html(p):
    if p["slug"] not in NOTES: return ""
    return '\n<h2>A note from Bear</h2><div class="note">' + "".join(f"<p>{md_inline(x)}</p>" for x in NOTES[p["slug"]]) + "</div>"

os.makedirs(SITE, exist_ok=True)
open(f"{SITE}/style.css", "w").write(CSS)
manifest = []
# ---------- the Field Guide online (guide_pages.py): the guide's published markdown as web pages, every register row at its own address ----------
import importlib.util as _ilu
sys.dont_write_bytecode = True   # no cache file left beside the tools
_gspec = _ilu.spec_from_file_location("guide_pages", os.path.join(os.path.dirname(os.path.abspath(__file__)), "guide_pages.py"))
guide_pages = _ilu.module_from_spec(_gspec); _gspec.loader.exec_module(guide_pages)
GUIDE_C = guide_pages.concept()
GUIDE_ONLINE_LINK = {GUIDE_C: '<a href="../../field-guide/">Read and search it online</a>',
                     "10.5281/zenodo.24126137": '<a href="../../field-guide/">Search the full edition online</a>'}   # the reader's edition
for p in papers:
    d = f"{SITE}/papers/{p['slug']}"; os.makedirs(d, exist_ok=True)
    url = f"{BASE}/papers/{p['slug']}/"
    pdf_name = f"{p['slug']}.pdf"
    tags = [f'<meta name="citation_title" content="{html.escape(p["title"])}">',
            f'<meta name="citation_author" content="{AUTHOR_META}">',
            f'<meta name="citation_publication_date" content="{meta_date(p["first"])}">',
            f'<meta name="citation_online_date" content="{meta_date(p["latest"])}">',
            f'<meta name="citation_doi" content="{p["concept"]}">',
            f'<meta name="citation_abstract_html_url" content="{url}">',
            f'<meta name="citation_language" content="{p["lang"]}">',
            '<meta name="DC.rights" content="https://creativecommons.org/licenses/by/4.0/">']
    for k in p["keywords"]:   # every keyword from the Zenodo record, no cap
        tags.append(f'<meta name="citation_keywords" content="{html.escape(k)}">')
    pdf_html = ""
    if not p["bundle"]:
        rid, key, link, size = mainpdf[p["recid"]]
        src = f"{DATA}/pdfs/{rid}.pdf"
        shutil.copyfile(src, f"{d}/{pdf_name}")
        tags.append(f'<meta name="citation_pdf_url" content="{url}{pdf_name}">')
        pdf_url = f"{url}{pdf_name}"
        pdf_html = f'<a class="primary" href="{pdf_name}">Read the paper (PDF, {mb(size)})</a>'
        zchk = next(x["checksum"] for x in p["files"] if x["key"] == key)
        manifest.append((p["slug"], pdf_name, size, zchk))
    else:
        npdf = sum(1 for x in p["files"] if x["key"].lower().endswith(".pdf"))
        pdf_html = ""
        pdf_url = None
    tags.append(jsonld(p, url, pdf_url))
    box = ""
    if p["n"] == ERRATUM_TARGET_N:
        ekey = next(x for x in erratum["files"] if x["key"].lower().endswith(".pdf"))
        shutil.copyfile(f"{DATA}/pdfs/{mainpdf_err}.pdf", f"{d}/erratum.pdf")
        manifest.append((p["slug"], "erratum.pdf", ekey["size"], ekey["checksum"]))
        box = (f'<div class="box"><strong>Correction.</strong> The first edition of this paper was corrected by an erratum published on {nice_date(erratum["first"])}, shown below; '
               f'the erratum states that the version of {nice_date(p["latest"])} carries the same corrections. <a href="erratum.pdf">Erratum (PDF)</a> · '
               f'<a href="https://doi.org/{erratum["concept"]}">doi.org/{erratum["concept"]}</a>'
               f'<div class="abstract">{erratum["abstract"]}</div></div>')
    if p["bundle"]:
        box += ('<div class="box">This record is a set of linked documents rather than a single paper. '
                f'Its files are on <a href="{p["zenodo_url"]}">Zenodo</a>.</div>')
    rel = related_links(p)
    rel_html = f'<h2>Related papers</h2><ul class="list">{"".join(rel)}</ul>' if rel else ""
    dates = f"First published {nice_date(p['first'])}"
    if p["latest"] != p["first"] and p["nver"] > 1:
        dates += f" · this version {nice_date(p['latest'])}"
        if p["concept"] in OWN_VERSION_BY_CONCEPT:
            dates += f" ({version_label(p)})"
    year = p["first"][:4]
    online = GUIDE_ONLINE_LINK.get(p["concept"], "")   # the Field Guide's pages link to the guide online
    actions = f'<div class="actions">{pdf_html}{online}<a href="{p["zenodo_url"]}">Record on Zenodo</a></div>'
    frame, short, pline = PLAIN[p["concept"]]
    plain_sentence = f"{frame} {pline}."
    desc = plain_sentence + " " + (summary_lead(p) or LEAD_BY_CONCEPT.get(p["concept"]) or lead(p["abstract_plain"], p["title"], limit=300))
    if len(desc) > 300:
        desc = desc[:299].rsplit(" ", 1)[0].rstrip(",;:—–- ") + "…"
    page = head(f"{short} — {pline} — {AUTHOR_DISPLAY}", desc, url, "\n".join(tags) + "\n", root="../../") + f"""<main>
<h1{la(p)}>{html.escape(p['title'])}</h1>
<p class="plain">{html.escape(plain_sentence)}</p>
<p class="byline">{AUTHOR_DISPLAY} · <a href="https://orcid.org/{ORCID}">ORCID {ORCID}</a></p>
<p class="meta">{dates}</p>
<p class="meta">DOI <a href="https://doi.org/{p['concept']}">{p['concept']}</a> · licence <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>
<p><span class="status">Preprint · not peer reviewed</span></p>
{actions}
{box}
{summary_html(p)}{note_html(p)}
<h2>Abstract</h2>
<div class="abstract"{la(p)}>{p['abstract']}</div>
{keywords_html(p)}
{threads_html(p)}{toys_html(p)}
<h2>How to cite</h2>
<p class="cite">Schulz, M. ({year}). {f'<span{la(p)}>' + html.escape(p['title']) + '</span>' if la(p) else html.escape(p['title'])}. Preprint, Zenodo. https://doi.org/{p['concept']}</p>
<p class="meta">Found a problem? <a href="https://github.com/BareMetalHacker/matthewschulz.net/issues/new/choose">Report a problem with this paper</a> on a short public form on GitHub. <a href="../../how-we-work/#found-a-problem">How we work</a> says what happens next.</p>
{rel_html}
{neighbours_html(p)}
</main>
""" + FOOT
    open(f"{d}/index.html", "w").write(page)

# ---------- papers list (newest first by first-published date) ----------
papers_sorted = sorted(papers, key=lambda p: (p["first"], p["n"]), reverse=True)
items = "".join(f'<li><a href="{p["slug"]}/"{la(p)}>{html.escape(p["title"])}</a>'
                f'<span class="s"{la(p)}>{html.escape(LEAD_BY_CONCEPT.get(p["concept"]) or lead(p["abstract_plain"], p["title"]))}</span>'
                f'<span class="d">{list_dates(p)} · doi.org/{p["concept"]}</span></li>' for p in papers_sorted)
os.makedirs(f"{SITE}/papers", exist_ok=True)
open(f"{SITE}/papers/index.html", "w").write(head(f"Papers — {AUTHOR_DISPLAY}", f"All preprints by {AUTHOR_DISPLAY}, newest first.", f"{BASE}/papers/", root="../") +
    f"""<main><h1>Papers</h1>
<p>All {len(papers)} preprints, newest first by the date each first appeared; a paper with a newer version also shows that version's number and date. Every paper is open access under CC BY 4.0 and has a permanent DOI on Zenodo. <a href="../atlas/">The atlas of the papers</a> shows them by family and by the keywords they share.</p>
<ul class="list">{items}</ul></main>
""" + FOOT)

# ---------- home ----------
latest5 = "".join(f'<li><a href="papers/{p["slug"]}/"{la(p)}>{html.escape(p["title"])}</a><span class="d">{list_dates(p)}</span></li>' for p in papers_sorted[:5])
ABOUT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "about.html")).read()
open(f"{SITE}/index.html", "w").write(head(AUTHOR_DISPLAY + " — research", "Preprints on coordinate-free holonomy instruments and their uses across many fields, by an independent researcher.", f"{BASE}/") +
    f"""<main><h1>{AUTHOR_DISPLAY}</h1>
{ABOUT}
<div class="actions"><a class="primary" href="papers/">All {len(papers)} papers</a><a href="atlas/">The atlas of the papers</a><a href="toys/">Toys you can open</a><a href="https://orcid.org/{ORCID}">ORCID {ORCID}</a></div>
<h2>Most recent</h2><ul class="list">{latest5}</ul></main>
""" + FOOT)

# ---------- the atlas page: every paper placed by shared keywords, in families; links and CSS do every highlight, and one pinned script adds zoom, move and turn ----------
# the atlas map's controls: zoom, move and turn it in its frame, or give it the whole window. Plain script, no library;
# without script the map is the same picture as before. Every highlight still works, because the drawing itself is untouched:
# the script only wraps it in one group it moves, and keeps dots and names the same size on screen while the map grows.
ATLAS_JS = """<script>
(function(){
var svg=document.querySelector("svg.map"); if(!svg||!svg.getScreenCTM||!svg.createSVGPoint) return;
var fig=svg.parentNode, NS="http://www.w3.org/2000/svg", vw=document.createElementNS(NS,"g");
while(svg.firstChild) vw.appendChild(svg.firstChild); svg.appendChild(vw); svg.classList.add("live");
var labs=[], fams=[];
[].forEach.call(vw.querySelectorAll("a"),function(a){var c=a.querySelector("circle"); if(!c) return;
  var cx=+c.getAttribute("cx"), cy=+c.getAttribute("cy"); labs.push({el:c,dot:1});
  [].forEach.call(a.querySelectorAll("text"),function(t){labs.push({el:t,cx:cx,cy:cy,dx:+t.getAttribute("x")-cx,dy:+t.getAttribute("y")-cy});});});
[].forEach.call(vw.querySelectorAll("text.fl"),function(t){fams.push({el:t,x:+t.getAttribute("x"),y:+t.getAttribute("y")});});
var k=1,th=0,ox=0,oy=0,KMIN=0.6,KMAX=10,C={x:500,y:340};
function apply(){
  var c=Math.cos(th), s=Math.sin(th), deg=-th*180/Math.PI;
  vw.setAttribute("transform","matrix("+[k*c,k*s,-k*s,k*c,ox,oy].join(" ")+")");
  labs.forEach(function(L){
    if(L.dot){L.el.setAttribute("r",6/k); L.el.style.strokeWidth=2/k; return;}
    var x=L.cx+(L.dx*c+L.dy*s)/k, y=L.cy+(-L.dx*s+L.dy*c)/k;   /* the name keeps its side of the dot on screen */
    L.el.setAttribute("x",x); L.el.setAttribute("y",y); L.el.style.fontSize=12/k+"px"; L.el.style.strokeWidth=3/k+"px";
    L.el.setAttribute("transform","rotate("+deg+" "+x+" "+y+")");});
  fams.forEach(function(F){F.el.style.fontSize=13/k+"px"; F.el.setAttribute("transform","rotate("+deg+" "+F.x+" "+F.y+")");});
  svg.classList.toggle("zin",k>=2.2);
}
function about(P,s,dth){   /* grow by s and turn by dth about the point P of the frame */
  var nk=Math.min(KMAX,Math.max(KMIN,k*s)); s=nk/k;
  var c=Math.cos(dth)*s, sn=Math.sin(dth)*s, dx=ox-P.x, dy=oy-P.y;
  ox=P.x+c*dx-sn*dy; oy=P.y+sn*dx+c*dy; k=nk; th+=dth; apply();
}
function pan(dx,dy){ox+=dx; oy+=dy; apply();}
function reset(){k=1; th=0; ox=0; oy=0; apply();}
function pt(e){var p=svg.createSVGPoint(); p.x=e.clientX; p.y=e.clientY; return p.matrixTransform(svg.getScreenCTM().inverse());}
var pts={}, moved=false;
svg.addEventListener("pointerdown",function(e){ if(e.pointerType==="mouse"&&e.button!==0) return; pts[e.pointerId]=pt(e); moved=false;
  if(Object.keys(pts).length===2){moved=true; Object.keys(pts).forEach(function(id){try{svg.setPointerCapture(+id);}catch(_){}});}});
svg.addEventListener("pointermove",function(e){ var q=pts[e.pointerId]; if(!q) return; var p=pt(e), ids=Object.keys(pts);
  if(ids.length===1){
    if(!moved){ if(Math.hypot(p.x-q.x,p.y-q.y)<4) return; moved=true; svg.classList.add("drag"); try{svg.setPointerCapture(e.pointerId);}catch(_){} }
    if(e.shiftKey) about(C,1,Math.atan2(p.y-C.y,p.x-C.x)-Math.atan2(q.y-C.y,q.x-C.x)); else pan(p.x-q.x,p.y-q.y);
  } else if(ids.length===2){
    var a=pts[ids[0]==e.pointerId?ids[1]:ids[0]], d0=Math.hypot(q.x-a.x,q.y-a.y), d1=Math.hypot(p.x-a.x,p.y-a.y);
    if(d0>1) about(a,d1/d0,Math.atan2(p.y-a.y,p.x-a.x)-Math.atan2(q.y-a.y,q.x-a.x));   /* the still finger holds, the moving one stretches and turns */
  }
  pts[e.pointerId]=p;});
function up(e){delete pts[e.pointerId]; if(!Object.keys(pts).length) svg.classList.remove("drag");}
svg.addEventListener("pointerup",up); svg.addEventListener("pointercancel",up);
svg.addEventListener("click",function(e){ if(moved){e.preventDefault(); e.stopPropagation(); moved=false;} },true);   /* a drag is not a click on a paper */
svg.addEventListener("wheel",function(e){ var u=e.deltaMode===1?20:1, dx=e.deltaX*u, dy=e.deltaY*u;
  if(e.ctrlKey||e.metaKey){ e.preventDefault(); about(pt(e),Math.exp(-dy*0.002),0); return; }   /* a trackpad pinch arrives as Ctrl and scroll */
  if(e.shiftKey){ e.preventDefault(); about(pt(e),1,(Math.abs(dy)>=Math.abs(dx)?dy:dx)*0.004); return; }   /* Shift and scroll turns it */
  if(!fig.classList.contains("big")) return;   /* on the page, scrolling scrolls the page */
  e.preventDefault(); var m=svg.getScreenCTM(); pan(-dx/m.a,-dy/m.a);},{passive:false});   /* in full screen, two-finger scrolling moves the map */
var g0=null;   /* Safari on a Mac trackpad or an iPad sends pinch and twist as gesture events: scale and rotation in degrees */
function gst(e){ if(Object.keys(pts).length>1) return; e.preventDefault(); g0={s:1,r:0}; }
function gch(e){ if(!g0||Object.keys(pts).length>1) return; e.preventDefault(); var P=svg.createSVGPoint(); P.x=e.clientX; P.y=e.clientY; P=P.matrixTransform(svg.getScreenCTM().inverse());
  about(P,e.scale/g0.s,(e.rotation-g0.r)*Math.PI/180); g0={s:e.scale,r:e.rotation}; }
svg.addEventListener("gesturestart",gst); svg.addEventListener("gesturechange",gch); svg.addEventListener("gestureend",function(e){g0=null; e.preventDefault();});
var bar=document.createElement("div"); bar.className="mapbar";
function btn(label,title,fn){var b=document.createElement("button"); b.type="button"; b.textContent=label; b.title=title; b.setAttribute("aria-label",title); b.addEventListener("click",fn); bar.appendChild(b); return b;}
btn("+","Zoom in",function(){about(C,1.4,0);}); btn("\\u2212","Zoom out",function(){about(C,1/1.4,0);});
btn("\\u21ba","Turn left",function(){about(C,1,-Math.PI/12);}); btn("\\u21bb","Turn right",function(){about(C,1,Math.PI/12);});
btn("Reset","Back to the first view",reset);
var big=btn("Full screen","Give the map the whole window",toggleBig);
var tip=document.createElement("span"); tip.className="tip";
tip.textContent="Drag to move the map, and in full screen scroll moves it too. A trackpad pinch, or Ctrl (\\u2318 on a Mac) and scroll, zooms it. Shift and scroll, or Shift and drag, turns it; in Safari a two-finger twist on the trackpad turns it too. On a touch screen, in full screen, one finger moves it and two fingers zoom and turn it. Zoom in and every paper shows its name.";
bar.appendChild(tip); fig.insertBefore(bar,svg);
function toggleBig(){ var on=!fig.classList.contains("big"); fig.classList.toggle("big",on); document.documentElement.classList.toggle("noscroll",on);
  big.textContent=on?"Close":"Full screen"; big.title=on?"Back to the page":"Give the map the whole window"; big.setAttribute("aria-label",big.title); }
fig.addEventListener("keydown",function(e){ if(e.target.tagName==="BUTTON"&&(e.key===" "||e.key==="Enter")) return;
  var a={"+":function(){about(C,1.4,0);},"=":function(){about(C,1.4,0);},"-":function(){about(C,1/1.4,0);},"[":function(){about(C,1,-Math.PI/12);},"]":function(){about(C,1,Math.PI/12);},"0":reset,
    "ArrowLeft":function(){pan(40,0);},"ArrowRight":function(){pan(-40,0);},"ArrowUp":function(){pan(0,40);},"ArrowDown":function(){pan(0,-40);}}[e.key];
  if(a){e.preventDefault(); a();}});
document.addEventListener("keydown",function(e){ if(e.key==="Escape"&&fig.classList.contains("big")) toggleBig(); });
fig.tabIndex=-1;
})();
</script>"""

def atlas_page():
    cs = sorted(p["concept"] for p in papers)   # dealt in concept order, so a new version of one paper moves no dot
    nf = len(FAMILIES)
    links = sorted({tuple(sorted((c, x))) for c in cs for x in NEIGH[c][:4]})
    maxw = max(_w(a, b) for a, b in links)
    centre = {i: (500 + 330 * math.cos(2 * math.pi * i / nf - math.pi / 2), 350 + 225 * math.sin(2 * math.pi * i / nf - math.pi / 2)) for i in range(nf)}
    rnd = random.Random(7)   # a fixed seed: the same data always draws the same map
    pos = {c: [centre[FAM_OF[c]][0] + rnd.uniform(-30, 30), centre[FAM_OF[c]][1] + rnd.uniform(-30, 30)] for c in cs}
    K = 40.0
    for it in range(700):   # a force layout: dots push apart, shared keywords pull, each family pulls toward its own centre
        t = 24 * (1 - it / 700) + 0.4
        disp = {c: [0.0, 0.0] for c in cs}
        for i, a in enumerate(cs):
            for b in cs[i + 1:]:
                dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]; d = math.hypot(dx, dy) + 0.01
                f = K * K / d / d
                disp[a][0] += dx * f; disp[a][1] += dy * f; disp[b][0] -= dx * f; disp[b][1] -= dy * f
        for a, b in links:
            dx, dy = pos[b][0] - pos[a][0], pos[b][1] - pos[a][1]; d = math.hypot(dx, dy) + 0.01
            f = 0.5 * d / K * (0.3 + 0.7 * _w(a, b) / maxw) * (1.0 if FAM_OF[a] == FAM_OF[b] else 0.25)
            disp[a][0] += dx * f; disp[a][1] += dy * f; disp[b][0] -= dx * f; disp[b][1] -= dy * f
        for c in cs:
            cx, cy = centre[FAM_OF[c]]
            disp[c][0] += (cx - pos[c][0]) * 2.4; disp[c][1] += (cy - pos[c][1]) * 2.4
            m = math.hypot(*disp[c]) + 1e-9
            pos[c][0] = min(930, max(70, pos[c][0] + disp[c][0] / m * min(m, t)))
            pos[c][1] = min(630, max(70, pos[c][1] + disp[c][1] / m * min(m, t)))
    for g, e in TWIN_OF.items(): pos[g] = [pos[e][0] + 13, pos[e][1] + 9]
    W_CH = 6.4   # rough width of a 12px label character, for keeping labels apart
    def box(x, y, txt, anchor):
        w = W_CH * len(txt); x0 = x if anchor == "start" else x - w
        return (x0, y - 11, x0 + w, y + 3)
    def hit(b, others): return any(not (b[2] < o[0] or o[2] < b[0] or b[3] < o[1] or o[3] < b[1]) for o in others)
    # family names: above each family's dots, nudged up or down until no two overlap
    fam_lab = {}
    for i in range(nf):
        xs = [pos[c] for c in cs if FAM_OF[c] == i]
        fx = min(890, max(110, sum(p[0] for p in xs) / len(xs))); fy = max(22, min(p[1] for p in xs) - 16)
        name = FAMILIES[i]
        for dy in [0, -16, 16, -32, 32, -48, 48, 64, -64, 80]:
            b = (fx - 3.6 * len(name), fy + dy - 12, fx + 3.6 * len(name), fy + dy + 3)
            if not hit(b, fam_lab.values()) and fy + dy > 14: fam_lab[i] = b; break
        else: fam_lab[i] = b
    # paper names: right of the dot, else left, above or below, avoiding the family names and the other names in the same family
    dot_lab = {}
    for i in range(nf):
        placed = list(fam_lab.values())
        for c in sorted((c for c in cs if FAM_OF[c] == i), key=lambda c: pos[c][1]):
            x, y = pos[c]; s = PLAIN[c][1]
            for (lx, ly, an) in [(x + 9, y + 4, "start"), (x - 9, y + 4, "end"), (x + 9, y - 10, "start"), (x + 9, y + 18, "start"), (x - 9, y - 10, "end"), (x - 9, y + 18, "end")]:
                if an == "start" and lx + W_CH * len(s) > 995: continue
                if an == "end" and lx - W_CH * len(s) < 5: continue
                b = box(lx, ly, s, an)
                if not hit(b, placed): break
            placed.append(b); dot_lab[c] = (lx, ly, an)
    # names for the "papers with toys" view, which shows names from several families at once: each avoids every dot,
    # the family names and the names placed before it, so they get places of their own
    toy_lab, obst = {}, list(fam_lab.values()) + [(pos[c][0] - 7, pos[c][1] - 7, pos[c][0] + 7, pos[c][1] + 7) for c in cs]
    for c in sorted((c for c in cs if c in TOYS_OF and c not in TWIN_OF), key=lambda c: (pos[c][1], c)):
        x, y = pos[c]; s = PLAIN[c][1]; own = (x - 7, y - 7, x + 7, y + 7); others = [o for o in obst if o != own]
        def overlap(b): return sum(max(0, min(b[2], o[2]) - max(b[0], o[0])) * max(0, min(b[3], o[3]) - max(b[1], o[1])) for o in others)
        cands = [(lx, ly, an) for (lx, ly, an) in [(x + 9, y + 4, "start"), (x - 9, y + 4, "end"), (x + 9, y - 10, "start"), (x + 9, y + 18, "start"),
                 (x - 9, y - 10, "end"), (x - 9, y + 18, "end"), (x + 9, y - 24, "start"), (x - 9, y - 24, "end"), (x + 9, y + 32, "start"), (x - 9, y + 32, "end")]
                 if (an == "start" and lx + W_CH * len(s) <= 995) or (an == "end" and lx - W_CH * len(s) >= 5)]
        lx, ly, an = min(cands, key=lambda q: overlap(box(*q[:2], s, q[2])))   # the first clear place, else the least crowded one
        obst.append(box(lx, ly, s, an)); toy_lab[c] = (lx, ly, an)
    shared, kid = SHARED, KID
    E = html.escape
    def cls(c):   # t: a paper with toys (a translated edition, tc, lights its dot but leaves the name to its original)
        mark = ("tc " if c in TWIN_OF else "t ") if c in TOYS_OF else ""
        return (f"n f{FAM_OF[c]} " + mark + " ".join(kid[k] for k in sorted(TAGS[c]) if k in kid)
                + "".join(f" th-{th['id']}" for th in THREADS if (th["id"], c) in THREAD_N))
    # links the papers declare in their own Zenodo records (supplements, references, citations, parts), resolved to
    # concept DOIs exactly as each paper page's related list is, and kept only where both ends are papers on this site
    def _rc(x): i = x["identifier"].lower(); return v2c.get(i, i)
    _cs = set(cs)
    decl = sorted({tuple(sorted((p["concept"], _rc(x)))) for p in papers for x in p["related"]
                   if x.get("scheme") == "doi" and x["identifier"].lower().startswith("10.5281/zenodo") and _rc(x) in _cs and _rc(x) != p["concept"]})
    svg_decl = "".join('<line class="dl' + (f" f{FAM_OF[a]}" if FAM_OF[a] == FAM_OF[b] else "") + f'" x1="{pos[a][0]:.1f}" y1="{pos[a][1]:.1f}" x2="{pos[b][0]:.1f}" y2="{pos[b][1]:.1f}"/>' for a, b in decl)
    print(f"atlas: declared links between site papers: {len(decl)} pairs, touching {len({x for e in decl for x in e})} of {len(cs)} papers")
    svg_links = "".join(f'<line x1="{pos[a][0]:.1f}" y1="{pos[a][1]:.1f}" x2="{pos[b][0]:.1f}" y2="{pos[b][1]:.1f}" class="'
                        + (f"f{FAM_OF[a]} " if FAM_OF[a] == FAM_OF[b] else "") + " ".join(kid[k] for k in sorted(TAGS[a] & TAGS[b]) if k in kid) + '"/>' for a, b in links)
    svg_nodes = "".join(f'<a href="../papers/{by_concept[c]["slug"]}/" class="{cls(c)}"><circle cx="{pos[c][0]:.1f}" cy="{pos[c][1]:.1f}" r="6"/>'
                        f'<text x="{dot_lab[c][0]:.1f}" y="{dot_lab[c][1]:.1f}" text-anchor="{dot_lab[c][2]}"{la(by_concept[c])}>{E(PLAIN[c][1])}</text>'
                        + (f'<text class="tl" x="{toy_lab[c][0]:.1f}" y="{toy_lab[c][1]:.1f}" text-anchor="{toy_lab[c][2]}"{la(by_concept[c])}>{E(PLAIN[c][1])}</text>' if c in toy_lab else "")
                        + f'<title>{E(PLAIN[c][1])} · {E(FAMILIES[FAM_OF[c]])}</title></a>' for c in cs)
    svg_fam = "".join(f'<text x="{(b[0]+b[2])/2:.1f}" y="{b[3]-3:.1f}" text-anchor="middle" class="fl fl{i}">{E(FAMILIES[i])}</text>' for i, b in fam_lab.items())
    css = ["svg.map{width:100%;height:auto;border:1px solid var(--line);border-radius:4px;display:block}",
           ":root{--hi:#257de0;--ctx:#8a877f}@media (prefers-color-scheme:dark){:root{--hi:#338ced;--ctx:#77746c}}",
           ".map line{stroke:var(--line);stroke-width:1}.map circle{fill:var(--ctx);stroke:var(--bg);stroke-width:2}",
           ".map a text{display:none;font:12px system-ui,sans-serif;fill:var(--ink);paint-order:stroke;stroke:var(--bg);stroke-width:3px}",
           ".map a:hover text:not(.tl),.map a:focus text:not(.tl){display:block}.map a:hover circle,.map a:focus circle{fill:var(--hi)}",
           ".map .fl{font:600 13px system-ui,sans-serif;fill:var(--soft)}",
           ".chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.8rem 0}.chips a{font:.85rem system-ui,sans-serif;border:1px solid var(--line);background:var(--note);color:var(--ink);border-radius:999px;padding:.25rem .65rem;text-decoration:none}",
           ".chips a span{color:var(--soft)}.hl{display:block;height:0;scroll-margin-top:1rem}",
           ".hl:not(#map):target~figure circle{opacity:.22}.hl:not(#map):target~figure line{opacity:.35}",   # "Show all" (#map) dims nothing
           "ul.fam,ul.tags{padding-left:1.1rem}ul.fam li,ul.tags li{margin:.35rem 0}.d{color:var(--soft);font-size:.9rem}",
           "figure{margin:1rem 0}figcaption{color:var(--soft);font-size:.9rem;margin-top:.4rem}",
           ".mapbar{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;margin:.4rem 0}.mapbar button{font:.9rem system-ui,sans-serif;border:1px solid var(--line);background:var(--note);color:var(--ink);border-radius:6px;padding:.25rem .6rem;min-width:2.3rem;cursor:pointer}",
           ".mapbar .tip{color:var(--soft);font:.8rem system-ui,sans-serif;flex-basis:100%}.map.live{cursor:grab;-webkit-user-select:none;user-select:none}.map.live.drag{cursor:grabbing}.map line{vector-effect:non-scaling-stroke}",
           ".declbox{position:absolute;opacity:0;width:1px;height:1px}.decllab{display:inline-block;font:.85rem system-ui,sans-serif;border:1px dashed var(--line);background:var(--bg);color:var(--ink);border-radius:999px;padding:.25rem .65rem;cursor:pointer;margin:.2rem 0}.decllab span{color:var(--soft)}",
           "#decl:checked+.decllab{background:var(--note);border-style:solid}#decl:focus-visible+.decllab{outline:2px solid var(--hi)}.map g.decl{display:none}#decl:checked~figure .map g.decl{display:inline}.map line.dl{stroke:var(--soft);stroke-dasharray:4 3;opacity:.75}",
           ".map.zin a text:not(.tl){display:block}.hl:not([id=map]):target~figure .zin a text{opacity:.3}",   # zoomed in, every name shows; with a choice made, the others fade
           "figure.big{position:fixed;inset:0;z-index:50;margin:0;padding:.5rem;background:var(--bg);display:flex;flex-direction:column}figure.big svg.map{flex:1 1 0;min-height:0;width:100%;height:100%;touch-action:none}figure.big figcaption{display:none}html.noscroll{overflow:hidden}"]
    for i in range(nf):
        css.append(f"#f{i}:target~figure .f{i} text{{opacity:1}}#f{i}:target~figure .f{i} circle{{fill:var(--hi);opacity:1}}#f{i}:target~figure line.f{i}{{stroke:var(--hi);opacity:1;stroke-width:2}}"
                   f"#f{i}:target~figure .f{i} text:not(.tl){{display:block}}#f{i}:target~figure .fl{i}{{fill:var(--ink)}}")
    for k, n in kid.items():
        css.append(f"#{n}:target~figure .{n} text{{opacity:1}}#{n}:target~figure .{n} circle{{fill:var(--hi);opacity:1}}#{n}:target~figure line.{n}{{stroke:var(--hi);opacity:1;stroke-width:2}}")
    css.append("#toys:target~figure .t text,#toys:target~figure .tc text{opacity:1}#toys:target~figure .t circle,#toys:target~figure .tc circle{fill:var(--hi);opacity:1}#toys:target~figure .t text.tl{display:block}#toys:target~figure .t text:not(.tl){display:none}")
    for th in THREADS:
        css.append(f"#th-{th['id']}:target~figure .th-{th['id']} text{{opacity:1}}#th-{th['id']}:target~figure .th-{th['id']} circle{{fill:var(--hi);opacity:1}}#th-{th['id']}:target~figure .th-{th['id']} text:not(.tl){{display:block}}")
    chips = ("".join(f'<a href="#f{i}">{E(n)} <span>{sum(1 for c in cs if FAM_OF[c] == i)}</span></a>' for i, n in enumerate(FAMILIES))
             + f'<a href="#toys">Papers with toys <span>{len(TOYS_OF)}</span></a>'
             + "".join(f'<a href="#th-{th["id"]}">{E(th["name"])}, a thread from the field guide <span>{sum(1 for k in THREAD_N if k[0] == th["id"])}</span></a>' for th in THREADS)
             + '<a href="#map">Show all</a>')
    targets = "".join(f'<span class="hl" id="f{i}"></span>' for i in range(nf)) + "".join(f'<span class="hl" id="{n}"></span>' for n in kid.values()) + "".join(f'<span class="hl" id="th-{th["id"]}"></span>' for th in THREADS) + '<span class="hl" id="toys"></span><span class="hl" id="map"></span>'
    def toy_link(c): return f' · <a href="../toys/#{by_concept[c]["slug"]}">toys</a>' if c in TOYS_OF else ""
    fam_lists = "".join(f'<h3>{E(n)}</h3><ul class="fam">' + "".join(
        f'<li><a href="../papers/{by_concept[c]["slug"]}/"{la(by_concept[c])}>{E(by_concept[c]["title"])}</a>{toy_link(c)}</li>' for c in cs if FAM_OF[c] == i) + "</ul>" for i, n in enumerate(FAMILIES))
    tag_index = "".join(f'<li><a href="#{kid[k]}">{E(TAGNAME[k])}</a> <span class="d">{DF[k]} papers</span>: ' +
        ", ".join(f'<a href="../papers/{by_concept[c]["slug"]}/"{la(by_concept[c])}>{E(PLAIN[c][1])}</a>' for c in cs if k in TAGS[c]) + "</li>" for k in shared)
    thread_lists = "".join(
        f'<h3 id="thread-{th["id"]}">{E(th["name"])}</h3><p class="d">From {E(th["source"])}. A paper is placed on it when its own text uses these names {th["at_least"]} or more times in all: {E(th["names"])}.</p><ul class="fam">'
        + "".join(f'<li><a href="../papers/{by_concept[c]["slug"]}/"{la(by_concept[c])}>{E(by_concept[c]["title"])}</a> <span class="d">{THREAD_N[(th["id"], c)]}</span></li>'
                  for c in sorted((c for c in cs if (th["id"], c) in THREAD_N), key=lambda c: (-THREAD_N[(th["id"], c)], by_concept[c]["slug"]))) + "</ul>" for th in THREADS)
    n = len(cs)
    desc = f"A map of all {n} papers by {AUTHOR_DISPLAY}, placed by the keywords they share, in {nf} families, with an index of every keyword two or more of the papers have in common."
    body = head(f"The atlas of the papers — {AUTHOR_DISPLAY}", desc, f"{BASE}/atlas/", "<style>\n" + "\n".join(css) + "\n</style>\n", root="../") + f"""<main>
<h1>The atlas of the papers</h1>
<p>Every paper on this site carries the keywords it was published with on Zenodo. This map places all {n} papers by the keywords they share. Two papers sit close together when they have rare keywords in common, and a line joins each paper to its four strongest neighbours. The papers fall into {nf} families.</p>
<p>Choose a family below to light up its papers, or the papers that come with <a href="../toys/">toys you can open</a>, or choose any keyword in the index further down the page. Point at a dot to see its paper's name, and open the dot to read the paper.</p>
<nav class="chips" aria-label="Families">{chips}</nav>
{targets}
<input type="checkbox" id="decl" class="declbox"><label for="decl" class="decllab">Also draw the links the papers declare in their Zenodo records <span>{len(decl)}</span></label>
<figure>
<svg class="map" viewBox="0 0 1000 680" role="img" aria-label="Map of {n} papers placed by shared keywords, in {nf} families">
<g class="decl">{svg_decl}</g><g>{svg_links}</g><g>{svg_fam}</g><g>{svg_nodes}</g></svg>
<figcaption>A keyword shared by few papers pulls them together more strongly than one shared by many, and papers of one family are held near each other. Spelling twins, such as pre-registration and preregistration, count as one keyword. The dashed lines, when drawn, are the links the papers themselves declare in their Zenodo records, such as a supplement, a reference, a citation or a part, between papers on this site; like the threads, they light connections without moving the map. The Greek edition of <em>The Sky's Leftover, in Bronze and Silk</em> sits beside the English one and is matched on its keywords.</figcaption>
</figure>
{ATLAS_JS}
<h2>The families</h2>
{fam_lists}
<h2>Threads from the field guide</h2>
<p>Some lessons run through many papers without being among their keywords. <a href="../papers/{FG_SLUG}/"><em>Loop Walking</em></a>, the field guide to this work, names them and gives the words each goes by in different fields. A thread here is one of those lessons, found in each paper&#8217;s own text: a paper is placed on it when its text uses the thread&#8217;s names often enough. A thread lights its papers on the map but does not move them, since the map is drawn from the keywords alone.</p>
{thread_lists}
<h2>Every keyword shared by two or more papers</h2>
<p>{len(shared)} of the {len(DF)} different keywords on the papers appear on two or more of them. Choose one to light up its papers on the map. The others belong to one paper each and are listed on that paper's page.</p>
<ul class="tags">{tag_index}</ul>
</main>
""" + FOOT
    os.makedirs(f"{SITE}/atlas", exist_ok=True)
    open(f"{SITE}/atlas/index.html", "w").write(body)
    return n, len(links), len(shared), len(DF)
_atlas = atlas_page()

# ---------- the toy shelf: every toy, filed under the paper it demonstrates, that paper's family and its shared keywords ----------
toy_manifest = []
def toys_page():
    E = html.escape
    for t in TOYS:   # each toy is copied byte for byte; check_site.py checks it against Zenodo again
        os.makedirs(os.path.dirname(f"{SITE}/{t['path']}"), exist_ok=True)
        shutil.copyfile(t["src"], f"{SITE}/{t['path']}")
        toy_manifest.append((t["path"], t["size"], t["checksum"]) + ((t["zip"],) if t["zip"] else ()))
    def toy_li(t, here):
        others = [q for q in t["also"] if q is not here]
        note = "".join(f' · also published with <a href="../papers/{q["slug"]}/"{la(q)}>{E(q["title"])}</a>' for q in others)
        if t["zip"]: note += f' · published on Zenodo inside “{E(t["zip"]["key"])}”'
        elif t["key"] != t["name"]: note += f' · published on Zenodo as “{E(t["key"])}”'
        return f'<li><a href="{t["path"][5:]}"{la(t["paper"])}>{E(t["title"])}</a><span class="d">{size_txt(t["size"])}{note}</span>{try_html(t)}</li>'
    order = []   # one block per paper; a translated edition's toys sit inside its original's block
    for t in TOYS:
        c = _orig(t["paper"]["concept"])
        if c not in order: order.append(c)
    order.sort(key=lambda c: FAM_OF[c])   # family order, and within a family the order of site_toys.txt
    out, fam_seen = [], set()
    for c in order:
        p, f = by_concept[c], FAM_OF[c]
        if f not in fam_seen:
            fam_seen.add(f)
            out.append(f'<h2>{E(FAMILIES[f])}</h2><p class="meta"><a href="../atlas/#f{f}">This family on the atlas</a></p>')
        ks = sorted((k for k in TAGS[c] if k in KID), key=lambda k: (-DF[k], TAGNAME[k].lower()))   # the most widely shared first
        chips = "".join(f'<a href="../atlas/#{KID[k]}">{E(TAGNAME[k])} <span>{DF[k]}</span></a>' for k in ks[:12])
        if len(ks) > 12: chips += f'<a href="../papers/{p["slug"]}/#keywords">and {len(ks) - 12} more on its page</a>'
        if not ks: chips = '<span class="d">It shares no keyword with another paper.</span>'
        own = [t for t in TOYS if t["paper"] is p]
        out.append(f'<section id="{p["slug"]}"><h3><a href="../papers/{p["slug"]}/"{la(p)}>{E(p["title"])}</a></h3>'
                   + (f'<nav class="chips" aria-label="Keywords it shares">{chips}</nav>' if chips else "")
                   + f'<ul class="list">{"".join(toy_li(t, p) for t in own)}</ul>')
        for g in TWINS_OF.get(c, []):
            gt = [t for t in TOYS if t["paper"]["concept"] == g]
            if gt:
                q = by_concept[g]
                out.append(f'<p class="meta" id="{q["slug"]}">The same toys in {"Greek" if q["lang"] == "el" else q["lang"]}, published with <a href="../papers/{q["slug"]}/"{la(q)}>{E(q["title"])}</a>:</p>'
                           f'<ul class="list">{"".join(toy_li(t, q) for t in gt)}</ul>')
        out.append("</section>")
    big = [t for t in TOYS if t["size"] >= 1e6]
    big_txt = (" Two are large files: " if len(big) == 2 else f" {len(big)} are large files: ") + " and ".join(f"{E(t['title'])} ({size_txt(t['size'])})" for t in big) + "." if big else ""
    css = (".chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.5rem 0}.chips a{font:.82rem system-ui,sans-serif;border:1px solid var(--line);background:var(--note);color:var(--ink);"
           "border-radius:999px;padding:.2rem .6rem;text-decoration:none}.chips a span{color:var(--soft)}section{margin:0 0 1.4rem}h3{margin:1.2rem 0 .3rem;font-size:1.05rem}")
    n, m = len(TOYS), len(TOYS_OF)
    desc = f"The {n} interactive toys published with the papers of {AUTHOR_DISPLAY}, to open in the browser exactly as published, each filed under the paper it demonstrates, its family and its keywords."
    body = head(f"Toys you can open — {AUTHOR_DISPLAY}", desc, f"{BASE}/toys/", f"<style>{css}</style>\n", root="../") + f"""<main>
<h1>Toys you can open</h1>
<p>{n} interactive toys were published with {m} of the papers. Each one is here exactly as it was published on Zenodo, and every byte of it is checked against Zenodo whenever the site is rebuilt. Some were published inside a zip of the paper's files; each of those is served exactly as it sits in the zip, and the zip is checked against Zenodo. Open one and it runs in your browser.</p>
<p>Each toy is filed under the paper it demonstrates, and the papers are grouped in their families, as on <a href="../atlas/">the atlas</a>. Under each paper are up to twelve of the keywords it shares with other papers, the most widely shared first, each with the number of papers that carry it. Choose a keyword to see all of those papers light up on the atlas.</p>
<p class="meta">The papers and their toys are by {AUTHOR_DISPLAY} · mattschulz97@protonmail.com · https://matthewschulz.net.{big_txt}</p>
{"".join(out)}
</main>
""" + FOOT
    os.makedirs(f"{SITE}/toys", exist_ok=True)
    open(f"{SITE}/toys/index.html", "w").write(body)
    return n, m
_toys = toys_page()

# ---------- how we work: one page on the team's method; its words live in how_we_work.md beside this file ----------
def how_we_work_page():
    E = html.escape
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "how_we_work.md"), encoding="utf-8").read()
    blocks = [b.strip() for b in src.split("\n\n") if b.strip()]
    assert blocks[0].startswith("# "), "how_we_work.md must open with its # title"
    title, out, desc = blocks[0][2:].strip(), [], ""
    out.append(f"<h1>{E(title)}</h1>")
    for b in blocks[1:]:
        if b.startswith("## "): out.append(f'<h2 id="{re.sub(r"[^a-z0-9]+", "-", b[3:].strip().lower()).strip("-")}">{E(b[3:].strip())}</h2>')   # an id on each heading, so a page can link to a section
        elif b.startswith('Matthew "Bear" Schulz, with Claude'): out.append(f'<p class="meta">{md_inline(b)}</p>')
        elif b.startswith("> "):   # a quoted block is a box (the site's .box style); a line holding only ">" parts its paragraphs
            assert all(l == ">" or l.startswith("> ") for l in b.split("\n")), "a box's every line starts with '> '"
            paras = [x.strip() for x in "\n".join(l[2:] for l in b.split("\n")).split("\n\n") if x.strip()]
            out.append('<div class="box">' + "".join(f"<p>{md_inline(x)}</p>" for x in paras) + "</div>")
        else:
            out.append(f"<p>{md_inline(b)}</p>")
            desc = desc or plain(b)
    body = head(f"{title} — {AUTHOR_DISPLAY}", desc, f"{BASE}/how-we-work/", root="../") + "<main>\n" + "\n".join(out) + "\n</main>\n" + FOOT
    os.makedirs(f"{SITE}/how-we-work", exist_ok=True)
    open(f"{SITE}/how-we-work/index.html", "w").write(body)
    return len([w for w in src.split() if w != ">"])
_hww = how_we_work_page()

_guide_rec = next(h for h in recs.values() if h["conceptdoi"] == GUIDE_C)
_guide = guide_pages.build(DATA, SITE, BASE, _guide_rec, by_concept[GUIDE_C]["nver"], head, FOOT, nice_date)

# ---------- robots, sitemap, CNAME, 404, .nojekyll ----------
open(f"{SITE}/robots.txt", "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n")
urls = ([f"{BASE}/", f"{BASE}/papers/", f"{BASE}/atlas/", f"{BASE}/toys/", f"{BASE}/how-we-work/"] + [f"{BASE}/papers/{p['slug']}/" for p in papers_sorted]
        + [f"{BASE}/{t['path']}" for t in TOYS] + _guide["urls"])
open(f"{SITE}/sitemap.xml", "w").write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    "".join(f"  <url><loc>{u}</loc><lastmod>{BUILD_DATE}</lastmod></url>\n" for u in urls) + "</urlset>\n")
if len(sys.argv) > 4 and sys.argv[4] == "cname":
    open(f"{SITE}/CNAME", "w").write("matthewschulz.net")   # same bytes as the file GitHub writes from Pages settings
open(f"{SITE}/.nojekyll", "w").write("")
# files that must sit at the site root exactly as given (e.g. Google Search Console verification)
_static = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
for _f in sorted(os.listdir(_static)) if os.path.isdir(_static) else []:
    shutil.copyfile(os.path.join(_static, _f), f"{SITE}/{_f}")
open(f"{SITE}/404.html", "w").write(head("Page not found", "Page not found", f"{BASE}/404.html", root=BASE + "/") +
    f'<main><h1>Page not found</h1><p>The papers are listed on <a href="{BASE}/papers/">the papers page</a>.</p></main>\n' + FOOT)
json.dump([dict(slug=p["slug"], n=p["n"], concept=p["concept"], title=p["title"], first=p["first"], bundle=p["bundle"]) for p in papers_sorted],
          open(f"{SITE}/../site_index.json", "w"), indent=1)
json.dump(manifest, open(f"{SITE}/../pdf_manifest.json", "w"), indent=1)
json.dump(toy_manifest, open(f"{SITE}/../toy_manifest.json", "w"), indent=1)
print("summaries", len(SUMMARY), "| summaries of an older version:", STALE)
print("notes", len(NOTES), "pages:", sorted(NOTES))
print("toy lines", len(TRY), "of", len(TOYS), "toys")
print("how we work page:", _hww, "words")
print("field guide online: record", _guide["record"], "md5", _guide["md5"], "| pages", _guide["parts"], "+ search | rows", _guide["rows"], "| pictures", _guide["pictures"], f"({_guide['picture_bytes']} bytes) | domains", _guide["domains"], "| rows.json", _guide["rows_file_bytes"], "bytes")
print("papers", len(papers), "pdfs", len(manifest), "| atlas: papers %d, links %d, shared keywords %d of %d" % _atlas, "| toys %d from %d papers" % _toys)
