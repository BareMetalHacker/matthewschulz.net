# Tools that build the site

The site in `docs/` is generated from the author's Zenodo records. Nothing in `docs/` is edited by hand.

## Rebuild after a new paper is published on Zenodo

```
python3 tools/fetch_zenodo.py ../site_data              # records, version history, PDFs (md5-checked)
python3 tools/fetch_toys.py ../site_data                # the toys in site_toys.txt (md5-checked)
python3 tools/fetch_guide.py ../site_data               # the Field Guide's markdown and rows, as site_guide.txt names them (md5-checked)
python3 tools/build_site.py ../site_data docs YYYY-MM-DD cname
python3 tools/check_site.py docs ../site_data pdf_manifest.json
```

`fetch_zenodo.py` finds the author's records by name and keeps those carrying the author's ORCID
(plus the records listed in `NO_ORCID_RECORDS`). `build_site.py` writes one page per paper, a papers
list, the home page, `robots.txt`, `sitemap.xml` and `CNAME`; the date argument is the sitemap's
`lastmod`. `check_site.py` checks every internal link, the Google Scholar tags on every paper page,
that every PDF matches Zenodo's md5, and scans the text for working-note markers.
`crawl_preview.py URL` opens every page and PDF of a served copy in a headless browser.

## Decisions held in `build_site.py`

- The site lists exactly the papers named in `site_papers.txt`, one Zenodo concept DOI per line. That
  list follows the author's ORCID works list: a paper is added to it when it is added to ORCID.
- Records are singled out by concept DOI, never by position: `BUNDLE_C` (records with no single paper
  PDF, given abstract-only pages; empty since the December versions of Comparative Biosonar and Trust in the Dark added a Complete Edition PDF) and the erratum that is shown on the Integer Forest page.
- Page addresses are permanent once indexed (GitHub Pages cannot redirect), so `SLUG_BY_CONCEPT`
  fixes the shorter names, and every other name is derived from the title.
- Each paper page cites the concept DOI and dates the paper by its first published version.
- The home page text is `tools/about.html`.
- The toy shelf (`toys/`) serves the interactive HTML files named in `site_toys.txt`, each from the latest
  version of its paper's Zenodo record and byte for byte as published (`fetch_toys.py` and `check_site.py`
  both check Zenodo's md5). Toys keep their published file names, because some open one another by name.
  A toy published inside a zip is listed as `ZIP::path/in/zip.html`: the zip is checked against Zenodo's md5
  and the toy is served as exactly the bytes of that zip member (`check_site.py` checks both again).
  They are the only pages allowed to run scripts; `check_site.py` refuses a script anywhere else, and refuses
  any file under `toys/` that is not a listed toy matching Zenodo. Each toy is listed on its paper's page
  and filed on the shelf under its paper, that paper's family and its shared keywords, which link into the atlas.
- A paper's summary in our own words lives in `tools/summaries/<page name>.md`, written only after the
  paper's latest version has been read whole. Its first line names the record, version and date of that
  read; paragraphs are separated by blank lines, with **bold**, *italic* and [links](url). The page shows
  it above the abstract as "What this paper does", its first sentence becomes the page's description, and
  a summary of an older version still shows but says that a newer version has been published.
- The Field Guide online (`field-guide/`) is built by `guide_pages.py` from the markdown that the guide's latest
  Zenodo record publishes, named with its register rows file in `site_guide.txt`. The markdown is checked against
  Zenodo's md5 and rendered with markdown-it-py 4.3.0 (the build stops on any other version: `pip install
  markdown-it-py==4.3.0`); its pictures are written out byte for byte. There is a page for each part, every register
  row has its own address (`#row-N`), and a search page reads `rows.json` with one script, pinned in
  `site_scripts.txt` like the atlas's. Only the frame (the version line, read from the record, and the links
  between parts) is ours; `check_site.py` counts the guide's own marker words without flagging them, and checks the frame.
  When a new version of the guide is published under new file names, change the names in `site_guide.txt`.
- Sets are always walked in sorted order, so the same data builds the same bytes whatever Python's hash seed.
