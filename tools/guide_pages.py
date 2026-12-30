"""guide_pages.py — the Field Guide online: its published markdown shown as web pages, with every register row at its own address
and a search page. Called by build_site.py, which passes its own page head and footer so the guide wears the site's frame.

The text is the guide's own, exactly as its latest Zenodo record publishes it: the markdown is md5-checked against the record,
its pictures are written out byte for byte, and nothing is added inside the guide's text. The frame around it (the version line,
the links between parts, the search page) is ours.
Matthew "Bear" Schulz, with Claude (Anthropic) · mattschulz97@protonmail.com · https://matthewschulz.net"""
import base64, csv, hashlib, html, json, os, re

PINNED_RENDERER = "4.3.0"   # markdown-it-py; a different version may render differently, so the build stops rather than guess

def concept():
    """The guide's concept DOI, as site_guide.txt names it."""
    listfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_guide.txt")
    return next(l for l in open(listfile, encoding="utf-8") if l.strip() and not l.startswith("#")).split("\t")[0]

def _slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def build(DATA, SITE, BASE, rec, nver, head, FOOT, nice_date):
    import markdown_it
    assert markdown_it.__version__ == PINNED_RENDERER, f"the guide is rendered with markdown-it-py {PINNED_RENDERER} (pip install markdown-it-py=={PINNED_RENDERER}); found {markdown_it.__version__}"
    listfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site_guide.txt")
    line = next(l for l in open(listfile, encoding="utf-8") if l.strip() and not l.startswith("#"))
    concept, md_key, rows_key = line.rstrip("\n").split("\t")
    assert rec["conceptdoi"] == concept, "build_site passed a record that is not the one site_guide.txt names"
    def data(key):
        x = next((x for x in rec["files"] if x["key"] == key), None)
        assert x, f"site_guide.txt names {key}, which the latest record {rec['id']} does not publish"
        fn = f"{DATA}/guide/{rec['id']}__{key}"
        assert os.path.exists(fn), f"{fn} is missing: run fetch_guide.py"
        b = open(fn, "rb").read()
        assert "md5:" + hashlib.md5(b).hexdigest() == x["checksum"], f"{fn} differs from Zenodo's {key}"
        return b
    t = data(md_key).decode("utf-8")
    rows = list(csv.DictReader(data(rows_key).decode("utf-8").splitlines()))
    G = f"{SITE}/field-guide"
    os.makedirs(f"{G}/img", exist_ok=True); os.makedirs(f"{G}/search", exist_ok=True)

    # pictures: each inline picture written out as its own file, byte for byte (checked by encoding it back)
    pics = []
    def pic(m):
        data_ = base64.b64decode(m.group(2))
        assert base64.b64encode(data_).decode() == m.group(2), "a picture does not encode back to the same bytes"
        name = f"fig-{len(pics) + 1:02d}." + {"image/png": "png", "image/jpeg": "jpg", "image/svg+xml": "svg", "image/gif": "gif"}[m.group(1)]
        open(f"{G}/img/{name}", "wb").write(data_); pics.append(len(data_))
        return "\x00IMG\x00" + name
    t = re.sub(r"data:(image/[a-z+]+);base64,([A-Za-z0-9+/=]+)", pic, t)
    t = t.replace('<div style="page-break-before: always;"></div>', "")   # page breaks are for print only

    # parts: a page for each top-level heading (the station reference card stays with the walk); references get their own page
    lines = t.split("\n")
    cuts = sorted({i for i, l in enumerate(lines) if l.startswith("# ") and not l.startswith("# Station reference card")}
                  | {i for i, l in enumerate(lines) if l.strip() == "## References"}) + [len(lines)]
    assert cuts[0] == 0, "the guide's markdown must open with its title"
    parts = []
    for a, b in zip(cuts, cuts[1:]):
        title = re.sub(r"^#+\s*", "", lines[a]).strip()
        parts.append(("" if a == 0 else _slug(title)[:48].strip("-"), title, "\n".join(lines[a:b])))
    names = [p[0] for p in parts]
    assert len(set(names)) == len(names), "two parts of the guide would share a page name"

    md = markdown_it.MarkdownIt("commonmark", {"html": True}).enable("table")
    rowkeys = {(r["title"], r["row"]) for r in rows}
    page_of = {}
    def href(frm, to, frag=""):   # a link from page frm to page to ("" is the guide's front page)
        up = "" if frm == "" else "../"
        return (up + (to + "/" if to else "") or "./") + frag
    def nav(cur):
        items = [f'<a href="{href(cur, n)}"{" class=here" if n == cur else ""}>{html.escape("Start" if n == "" else ttl)}</a>' for n, ttl, _ in parts]
        return '<nav class="guide">' + " · ".join(items) + f' · <a href="{href(cur, "search")}"{" class=here" if cur == "search" else ""}>Search</a></nav>'
    m = rec["metadata"]
    VER = (f'Version {html.escape(m.get("version") or str(nver))} of the guide, published {nice_date(m["publication_date"])}'
           + (f' (Zenodo counts it as version {nver})' if (m.get("version") or "") != str(nver) else "")
           + '. These pages show the guide\'s own published text, rendered for the web. The PDF on Zenodo is the copy to cite: '
           + f'<a href="https://doi.org/{concept}">doi.org/{concept}</a>.')
    STYLE = ('<style>nav.guide{font-size:.85rem;line-height:1.8;margin:.4rem 0 1rem}nav.guide a.here{font-weight:bold;color:var(--ink)}'
             'main img{max-width:100%;height:auto}main table{border-collapse:collapse;font-size:.85rem;display:block;overflow-x:auto;margin:.8rem 0}'
             'main td,main th{border:1px solid var(--line);padding:.2rem .4rem;vertical-align:top}'
             'main [id^=row-]{scroll-margin-top:1rem}main [id^=row-]:target{background:var(--note);outline:4px solid var(--note)}'
             'mark{background:var(--note);color:var(--ink);font-weight:bold}</style>\n')
    PROBLEM = ('<p class="meta">Found a problem? <a href="https://github.com/BareMetalHacker/matthewschulz.net/issues/new/choose">Report it</a> '
               'on a short public form on GitHub, naming the row or section. <a href="{root}how-we-work/#found-a-problem">How we work</a> says what happens next.</p>')
    def frame(cur, title, desc, body):
        root = "../" if cur == "" else "../../"
        canon = f"{BASE}/field-guide/" + (cur + "/" if cur else "")
        top = f'<p class="meta">Loop Walking: A Field Guide to Hacking the Universe with Holonomy. {VER}</p>\n{nav(cur)}\n'
        page_title = f"{title} — Loop Walking, the Field Guide" if cur else f"{m['title'].strip()} — read and search it online"   # the front page names the guide once, from the record
        return (head(page_title, desc, canon, STYLE, root=root) + top
                + f"<main>\n{body}\n</main>\n" + nav(cur) + "\n" + PROBLEM.format(root=root) + "\n" + FOOT)

    seen = {}
    def post(h, cur):
        def hid(mt):
            base_ = _slug(html.unescape(re.sub(r"<[^>]+>", "", mt.group(2))))[:64] or "s"
            k = (cur, base_); seen[k] = seen.get(k, 0) + 1
            return f'<h{mt.group(1)} id="{base_ + ("" if seen[k] == 1 else "-" + str(seen[k]))}">{mt.group(2)}</h{mt.group(1)}>'
        h = re.sub(r"<h([1-6])>(.*?)</h\1>", hid, h)
        def rid(mt):
            if (html.unescape(mt.group(1)), mt.group(2)) in rowkeys:
                assert mt.group(2) not in page_of, f"row {mt.group(2)} appears twice"
                page_of[mt.group(2)] = cur
                return f'<p id="row-{mt.group(2)}"><strong>{mt.group(1)}</strong> ({mt.group(2)})'
            return mt.group(0)
        return re.sub(r"<p><strong>(.+?)</strong> \(([0-9a-z]+)\)", rid, h)
    plain = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    bodies = {}
    for cur, title, text in parts:
        body = post(md.render(text), cur).replace("\x00IMG\x00", ("img/" if cur == "" else "../img/"))
        for bad in ("<script", "javascript:", "<iframe", "<object", "<embed"):
            assert bad not in body.lower(), f"the guide's text would put {bad} on a page"
        assert not re.search(r"<[a-z]+[^>]*\son[a-z]+\s*=", body, re.I), "the guide's text would put an event handler on a page"
        bodies[cur] = body
        first_p = next((plain(x) for x in re.findall(r"<p>(.*?)</p>", body, re.S) if len(plain(x)) > 40), title)
        d = G if cur == "" else f"{G}/{cur}"; os.makedirs(d, exist_ok=True)
        open(f"{d}/index.html", "w", encoding="utf-8").write(frame(cur, title, first_p[:300], body))
    missing = sorted({r["row"] for r in rows} - set(page_of))
    assert not missing, f"register rows with no place on a page: {missing[:10]}"

    # search: every row (number, title, limb, domains, page, text) in one file beside one small script, pinned in site_scripts.txt
    ents = []
    for r in rows:
        mt = re.search(rf'<p id="row-{re.escape(r["row"])}">(.*?)</p>', bodies[page_of[r["row"]]], re.S)
        ents.append({"n": r["row"], "t": r["title"], "l": r["limb"], "d": [x.strip() for x in r["domains"].split(";") if x.strip()],
                     "p": page_of[r["row"]], "x": re.sub(r"^\s*[—–-]\s*", "", plain(mt.group(1))[len(f'{r["title"]} ({r["row"]})'):])})
        # the row's title and number are already in "t" and "n", so the text starts after them (the result shows them once, as its link)
        assert plain(mt.group(1)).startswith(f'{r["title"]} ({r["row"]})'), f"row {r['row']} does not open with its own title"
    json.dump(ents, open(f"{G}/search/rows.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    doms = sorted({d for e in ents for d in e["d"]})
    limbs = {}
    for cur, title, _ in parts:
        mm = re.match(r"(L\d) — (.+)", title)
        if mm: limbs[mm.group(1)] = mm.group(2)
    body = ('<h1>Search the Field Guide</h1>\n<p>Every one of the register\'s ' + str(len(ents)) + ' rows, searched in your browser: type words, '
            'and narrow by limb or by the kind of ground a lesson was learned on. Nothing you type leaves this page.</p>\n'
            '<p><input id="q" type="search" placeholder="words, for example: ceiling" aria-label="words to find" style="width:100%;max-width:28rem;font:inherit"></p>\n'
            '<p><select id="limb" aria-label="limb"><option value="">every limb</option>'
            + "".join(f'<option value="{k}">{k} {html.escape(v)}</option>' for k, v in sorted(limbs.items()))
            + '</select> <select id="dom" aria-label="domain"><option value="">every domain</option>'
            + "".join(f"<option>{html.escape(d)}</option>" for d in doms) + '</select></p>\n'
            '<p class="meta" id="count">The search needs JavaScript; every row can also be read on the pages above.</p>\n<ol id="out"></ol>\n'
            f"<script>{SEARCH_JS}</script>")
    open(f"{G}/search/index.html", "w", encoding="utf-8").write(frame("search", "Search", "Search every row of the Field Guide's register by words, limb and domain.", body))
    urls = [f"{BASE}/field-guide/" + (c + "/" if c else "") for c in names] + [f"{BASE}/field-guide/search/"]
    return dict(urls=urls, parts=len(parts), rows=len(ents), pictures=len(pics), picture_bytes=sum(pics), domains=len(doms),
                record=rec["id"], md5=hashlib.md5(data(md_key)).hexdigest(), rows_file_bytes=os.path.getsize(f"{G}/search/rows.json"))

# The search page's one script. It reads rows.json beside it and filters in the browser; it sends nothing anywhere.
SEARCH_JS = r"""
var R=[],q=document.getElementById('q'),L=document.getElementById('limb'),D=document.getElementById('dom'),o=document.getElementById('out'),c=document.getElementById('count');
function esc(s){return s.replace(/[&<>"]/g,function(ch){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch];});}
function rx(x){return x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');}
function snip(s,w){var i=w.length?s.toLowerCase().indexOf(w[0]):0;if(i<0)i=0;var a=Math.max(0,i-90);
 if(a>0){var sp=s.indexOf(' ',a);a=(sp>=0&&sp<i)?sp+1:a;}var b=Math.min(s.length,a+320);if(b<s.length){var sp2=s.lastIndexOf(' ',b);if(sp2>i)b=sp2;}
 return (a>0?'… ':'')+s.slice(a,b)+(b<s.length?' …':'');}
function run(){var w=q.value.toLowerCase().split(/\s+/).filter(Boolean),l=L.value,d=D.value;
 var hit=R.filter(function(e){var t=(e.t+' '+e.x).toLowerCase();return (!l||e.l===l)&&(!d||e.d.indexOf(d)>=0)&&w.every(function(x){return t.indexOf(x)>=0;});});
 c.textContent=hit.length+' of '+R.length+' rows'+(hit.length>60?' (the first 60 shown)':'');
 o.innerHTML=hit.slice(0,60).map(function(e){var h=esc(snip(e.x,w));w.forEach(function(x){if(x.length>1)h=h.replace(new RegExp('('+rx(esc(x))+')','gi'),'<mark>$1</mark>');});
  return '<li><a href="../'+(e.p?e.p+'/':'')+'#row-'+e.n+'"><strong>'+esc(e.t)+'</strong> ('+esc(e.n)+')</a> <span class="meta">'+esc(e.l)+' · '+esc(e.d.join(', '))+'</span><br>'+h+'</li>';}).join('');}
fetch('rows.json').then(function(r){return r.json();}).then(function(j){R=j;run();});
[q,L,D].forEach(function(x){x.addEventListener('input',run);});
"""
