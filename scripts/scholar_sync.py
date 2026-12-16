#!/usr/bin/env python3
"""Sync new publications from a Google Scholar profile into _bibliography/papers.bib.

How it works
  1. Read the public Scholar profile (title, authors, venue, year of every paper).
  2. Drop papers already in papers.bib (fuzzy title match) or listed in
     _data/scholar_ignore.yml, plus errata / author corrections.
  3. For each new paper, get proper metadata:
       Crossref (by title)  -> BibTeX from doi.org
       arXiv API (by title) -> @misc entry with eprint
       Scholar detail page  -> minimal entry (last resort)
  4. Prepend the new entries to papers.bib.

Standard library only. Usage:
  python3 scripts/scholar_sync.py            # write changes
  python3 scripts/scholar_sync.py --dry-run  # only report what would be added
"""

import argparse
import difflib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIB = os.path.join(ROOT, "_bibliography", "papers.bib")
IGNORE = os.path.join(ROOT, "_data", "scholar_ignore.yml")
SCHOLAR_ID = os.environ.get("SCHOLAR_ID", "gJCsz90AAAAJ")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
MATCH = 0.90  # title similarity needed to call two titles the same paper
SKIP_PREFIX = ("author correction", "correction", "erratum", "publisher correction", "retraction")

# Journal / conference name (lower-case substring) -> badge shown on the publications page.
ABBR = [
    ("light: science", "LSA"), ("light sci", "LSA"), ("elight", "eLight"),
    ("nature communications", "NC"), ("nature photonics", "NP"), ("nature machine", "NMI"),
    ("science advances", "SciAdv"), ("nature", "Nature"), ("science", "Science"),
    ("advanced photonics", "AP"), ("advanced materials", "AM"), ("advanced science", "AdvSci"),
    ("laser & photonics", "LPR"), ("laser \\& photonics", "LPR"), ("laser and photonics", "LPR"),
    ("optics express", "OE"), ("opt. express", "OE"), ("applied optics", "AO"), ("appl. opt", "AO"),
    ("optics letters", "OL"), ("opt. lett", "OL"), ("optica", "Optica"),
    ("optics and lasers in engineering", "OLEN"), ("optics & laser technology", "OLT"),
    ("optics and laser technology", "OLT"), ("photonics research", "PR"),
    ("pattern analysis and machine intelligence", "TPAMI"), ("transactions on image processing", "TIP"),
    ("computational imaging", "TCI"), ("geoscience and remote sensing", "TGRS"),
    ("acm trans", "TOG"), ("transactions on graphics", "TOG"),
    ("computer vision and pattern recognition", "CVPR"), ("cvpr", "CVPR"),
    ("international conference on computer vision", "ICCV"), ("iccv", "ICCV"),
    ("european conference on computer vision", "ECCV"), ("eccv", "ECCV"),
    ("neurips", "NeurIPS"), ("neural information processing", "NeurIPS"),
    ("learning representations", "ICLR"), ("aaai", "AAAI"),
    ("pattern recognition letters", "PRL"), ("neurocomputing", "NeuroC"),
    ("arxiv", "arXiv"), ("biorxiv", "bioRxiv"), ("research square", "Preprint"),
]


def get(url, accept=None, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Accept": accept} if accept else {})})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"  retry {url[:80]}: {e}", file=sys.stderr)
            time.sleep(5 * (i + 1))


def norm(t):
    t = unicodedata.normalize("NFKD", html.unescape(t or ""))
    t = re.sub(r"\\[a-zA-Z]+|[{}\\$]", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def similar(a, b):
    a, b = norm(a), norm(b)
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= MATCH


def abbr_for(*venues):
    """Badge for the first venue string that matches ABBR (whole-word match)."""
    for venue in venues:
        v = html.unescape(venue or "").lower()
        for key, ab in ABBR:
            if re.search(r"(?<![a-z])" + re.escape(key) + r"(?![a-z])", v):
                return ab
    # unknown venue: acronym of its main words, e.g. "Results in Engineering" -> "RE"
    for venue in venues:
        words = [w for w in re.findall(r"[A-Za-z]+", html.unescape(venue or ""))
                 if w.lower() not in {"of", "in", "on", "and", "the", "for", "a", "an", "journal", "preprint"}]
        if words and not re.match(r"\d", venue or ""):
            return "".join(w[0].upper() for w in words)[:6]
    return None


# ---------------------------------------------------------------- Scholar
def scholar_papers():
    papers, start = [], 0
    while True:
        url = (f"https://scholar.google.com/citations?user={SCHOLAR_ID}&hl=en"
               f"&cstart={start}&pagesize=100&sortby=pubdate")
        page = get(url)
        if "gsc_a_tr" not in page:
            if start == 0:
                raise RuntimeError("Google Scholar returned no publication list "
                                   "(probably a CAPTCHA / rate limit for this IP).")
            break
        rows = re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S)
        for row in rows:
            m = re.search(r'href="([^"]+)" class="gsc_a_at">(.*?)</a>', row, re.S)
            grays = re.findall(r'<div class="gs_gray">(.*?)</div>', row, re.S)
            year = re.search(r'class="gsc_a_h gsc_a_hc gs_ibl">(\d{4})<', row)
            papers.append({
                "title": html.unescape(re.sub("<.*?>", "", m.group(2))).strip(),
                "link": "https://scholar.google.com" + html.unescape(m.group(1)),
                "authors": html.unescape(re.sub("<.*?>", "", grays[0])) if grays else "",
                "venue": html.unescape(re.sub("<.*?>", "", grays[1])) if len(grays) > 1 else "",
                "year": year.group(1) if year else "",
            })
        if len(rows) < 100:
            break
        start += 100
        time.sleep(3)
    return papers


def scholar_detail(link):
    """Full author list + venue from the paper's Scholar page."""
    page = get(link)
    fields = dict(
        (html.unescape(re.sub("<.*?>", "", k)).strip().lower(), html.unescape(re.sub("<.*?>", "", v)).strip())
        for k, v in re.findall(r'<div class="gsc_oci_field">(.*?)</div><div class="gsc_oci_value">(.*?)</div>', page, re.S)
    )
    return fields


# ---------------------------------------------------------------- lookups
def crossref(title):
    q = urllib.parse.urlencode({"query.bibliographic": title, "rows": 5,
                                "select": "DOI,title,type,container-title"})
    items = json.loads(get("https://api.crossref.org/works?" + q))["message"]["items"]
    for it in items:
        if it.get("title") and similar(it["title"][0], title):
            return it
    return None


def doi_bibtex(doi):
    bib = get("https://doi.org/" + urllib.parse.quote(doi), accept="application/x-bibtex; charset=utf-8")
    return bib.strip() if bib.lstrip().startswith("@") else None


def arxiv(title):
    q = urllib.parse.urlencode({"search_query": f'ti:"{title}"', "max_results": 5})
    root = ET.fromstring(get("http://export.arxiv.org/api/query?" + q))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for e in root.findall("a:entry", ns):
        t = " ".join(e.find("a:title", ns).text.split())
        if similar(t, title):
            return {
                "title": t,
                "authors": [a.find("a:name", ns).text for a in e.findall("a:author", ns)],
                "year": e.find("a:published", ns).text[:4],
                "id": re.sub(r"v\d+$", "", e.find("a:id", ns).text.rsplit("/abs/", 1)[-1]),
            }
    return None


# ---------------------------------------------------------------- bibtex
def existing_titles(bib):
    return [re.sub(r"\s+", " ", m) for m in re.findall(r"(?im)^\s*title\s*=\s*[{\"](.+?)[}\"]\s*,?\s*$", bib)]


def existing_keys(bib):
    return set(re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib))


def make_key(authors, year, title, keys):
    first = norm(authors[0].split(",")[0] if "," in authors[0] else authors[0].split()[-1]).replace(" ", "") if authors else "anon"
    word = next((w for w in norm(title).split() if len(w) > 3), "paper")
    key, i = f"{first}{year}{word}", 1
    while key in keys:
        i += 1
        key = f"{first}{year}{word}{i}"
    keys.add(key)
    return key


def esc(s):
    return s.replace("&", r"\&").replace("%", r"\%") if s else s


MONTHS = {m[:3].lower(): m[:3] for m in "January February March April May June July August "
          "September October November December".split()}


def parse_bibtex(bib):
    """Split one BibTeX entry into (type, key, [(field, value), ...]); brace/quote aware."""
    m = re.match(r"\s*@(\w+)\s*\{\s*([^,\s]*)\s*,", bib)
    kind, key, i, fields = m.group(1).lower(), m.group(2), m.end(), []
    while True:
        f = re.compile(r"\s*([A-Za-z][\w-]*)\s*=\s*").match(bib, i)
        if not f:
            break
        name, i = f.group(1).lower(), f.end()
        if bib[i] in "{\"":
            close, depth, j = "}" if bib[i] == "{" else "\"", 0, i
            while True:
                c = bib[j]
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                if (close == "}" and depth == 0) or (close == '"' and c == '"' and j > i):
                    break
                j += 1
            val, i = bib[i + 1:j], j + 1
        else:
            v = re.compile(r"[^,}\s]+").match(bib, i)
            val, i = v.group(0), v.end()
        fields.append((name, val.strip()))
        c = re.compile(r"\s*,?").match(bib, i)
        i = c.end()
    return kind, key, fields


def clean_value(name, val):
    val = html.unescape(val)
    if name == "month":
        return MONTHS.get(val.strip("{}").lower()[:3], val)
    if name in ("title", "journal", "booktitle", "publisher"):
        val = re.sub(r"(?<!\\)&", r"\\&", val)
    if name == "url":
        val = val.replace("http://dx.doi.org/", "https://doi.org/")
    return val


def format_entry(kind, key, fields):
    order = ["abbr", "title", "author", "journal", "booktitle", "volume", "number", "pages",
             "year", "month", "doi", "url", "eprint", "archiveprefix", "bibtex_show"]
    drop = {"issn", "isbn", "publisher"}
    fields = [(n, v) for n, v in fields if n not in drop and v]
    fields.sort(key=lambda nv: order.index(nv[0]) if nv[0] in order else len(order))
    body = "".join(f"  {n} = {{{clean_value(n, v)}}},\n" for n, v in fields)
    return f"@{kind}{{{key},\n{body}}}"


def add_fields(bib, extra):
    """Insert extra fields right after the entry key line of a BibTeX string."""
    lines = "".join(f"  {k} = {{{v}}},\n" for k, v in extra.items() if v)
    return re.sub(r"^(@\w+\s*\{[^,]+,)\s*", lambda m: m.group(1) + "\n" + lines, bib, count=1)


def build_entry(p, keys):
    title = p["title"]
    # 1) published version via Crossref
    try:
        hit = crossref(title)
    except Exception as e:  # noqa: BLE001
        print(f"  crossref failed: {e}", file=sys.stderr)
        hit = None
    if hit:
        try:
            bib = doi_bibtex(hit["DOI"])
        except Exception as e:  # noqa: BLE001
            print(f"  doi.org failed: {e}", file=sys.stderr)
            bib = None
        if bib:
            kind, _, fields = parse_bibtex(bib)
            fd = dict(fields)
            alist = [a.strip() for a in fd.get("author", "").split(" and ") if a.strip()]
            year = (re.search(r"\d{4}", fd.get("year", "")) or [p["year"]])[0]
            key = make_key(alist, year, title, keys)
            if kind in ("inbook", "incollection") and "booktitle" in fd:
                kind = "inproceedings"  # bib.html shows the venue for inproceedings
            venue = fd.get("journal") or fd.get("booktitle") or ""
            fields = [("abbr", abbr_for(p["venue"], venue))] + fields + [("bibtex_show", "true")]
            bib = format_entry(kind, key, fields)
            return bib, f"Crossref DOI {hit['DOI']}"
    # 2) preprint via arXiv
    try:
        ax = arxiv(title)
    except Exception as e:  # noqa: BLE001
        print(f"  arxiv failed: {e}", file=sys.stderr)
        ax = None
    if ax:
        key = make_key(ax["authors"], ax["year"], title, keys)
        return (f"@misc{{{key},\n  abbr = {{arXiv}},\n  title = {{{esc(ax['title'])}}},\n"
                f"  author = {{{' and '.join(ax['authors'])}}},\n  year = {{{ax['year']}}},\n"
                f"  eprint = {{{ax['id']}}},\n  archivePrefix = {{arXiv}},\n  arxiv = {{{ax['id']}}},\n"
                f"  url = {{https://arxiv.org/abs/{ax['id']}}},\n  bibtex_show = {{true}},\n}}"), f"arXiv {ax['id']}"
    # 3) whatever Scholar knows
    d = {}
    try:
        d = scholar_detail(p["link"])
        time.sleep(3)
    except Exception as e:  # noqa: BLE001
        print(f"  scholar detail failed: {e}", file=sys.stderr)
    authors = [a.strip() for a in (d.get("authors") or p["authors"]).split(",") if a.strip() and a.strip() != "..."]
    venue = d.get("journal") or d.get("conference") or d.get("source") or d.get("book") or p["venue"]
    year = (re.search(r"\d{4}", d.get("publication date", "")) or [p["year"]])[0]
    key = make_key(authors, year, title, keys)
    kind, vfield = ("inproceedings", "booktitle") if d.get("conference") else ("article", "journal")
    fields = {"abbr": abbr_for(p["venue"], venue), "title": esc(title), "author": " and ".join(authors),
              vfield: esc(venue), "year": year, "volume": d.get("volume"), "pages": d.get("pages"),
              "url": p["link"], "bibtex_show": "true"}
    body = "".join(f"  {k} = {{{v}}},\n" for k, v in fields.items() if v)
    return f"@{kind}{{{key},\n{body}}}", "Scholar page only (check authors/venue)"


def load_ignore():
    """Tiny parser for _data/scholar_ignore.yml: {'titles': [...], 'venues': [...]}."""
    out, section = {"titles": [], "venues": []}, None
    if not os.path.exists(IGNORE):
        return out
    for line in open(IGNORE, encoding="utf-8"):
        if re.match(r"^(titles|venues):", line):
            section = line.split(":")[0]
            continue
        m = re.match(r"\s*-\s*(\"(.*?)\"|'(.*?)'|([^#]*?))\s*(#.*)?$", line)
        if section and m:
            val = (m.group(2) or m.group(3) or m.group(4) or "").strip()
            if val:
                out[section].append(val)
    return out


def apply_equal_marks(bib, papers):
    """Copy Scholar co-first marks ("Y Li*, S Chen*") into `equal = {1,2}` (author positions).

    Only touches entries whose Scholar author list carries '*' marks, so equal fields
    added by hand to other entries are left alone.
    """
    changed = []
    marked = []
    for p in papers:
        names = [a.strip() for a in p["authors"].split(",") if a.strip()]
        idx = [str(i + 1) for i, a in enumerate(names) if a.endswith("*") and a != "..."]
        if idx:
            marked.append((p["title"], ",".join(idx)))
    if not marked:
        return bib, changed
    starts = [m.start() for m in re.finditer(r"(?m)^@\w+\s*\{", bib)] + [len(bib)]
    out, last = [], 0
    for a, b in zip(starts, starts[1:]):
        entry = bib[a:b]
        t = re.search(r"(?im)^\s*title\s*=\s*[{\"](.+?)[}\"]\s*,?\s*$", entry)
        for title, idx in marked:
            if t and similar(t.group(1), title):
                cur = re.search(r"(?im)^\s*equal\s*=\s*\{([^}]*)\}", entry)
                if not cur or cur.group(1).replace(" ", "") != idx:
                    entry = re.sub(r"(?im)^\s*equal\s*=.*\n", "", entry)
                    entry = re.sub(r"^(@\w+\s*\{[^,]+,)[ \t]*\n", lambda m: f"{m.group(1)}\n  equal = {{{idx}}},\n", entry, count=1)
                    changed.append(f"- co-first marks {idx}: {title}")
                break
        out.append(bib[last:a] + entry)
        last = b
    return "".join(out) + bib[last:], changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    bib = open(BIB, encoding="utf-8").read()
    ignore = load_ignore()
    have = existing_titles(bib) + ignore["titles"]
    keys = existing_keys(bib)

    papers = scholar_papers()
    print(f"Scholar: {len(papers)} papers; papers.bib: {len(keys)} entries")
    new = []
    for p in papers:
        if norm(p["title"]).startswith(SKIP_PREFIX):
            continue
        if any(v.lower() in p["venue"].lower() for v in ignore["venues"]):
            continue
        if any(similar(p["title"], t) for t in have):
            continue
        if any(similar(p["title"], q["title"]) for q in new):  # Scholar duplicates
            continue
        new.append(p)

    report = []
    entries = []
    for p in new:
        print(f"+ {p['year']} {p['title']}")
        if args.dry_run:
            report.append(f"- {p['year']} {p['title']} ({p['venue']})")
            continue
        entry, src = build_entry(p, keys)
        entries.append(entry)
        report.append(f"- {p['year']} {p['title']} — source: {src}")
        time.sleep(1)

    if entries:
        header_end = re.search(r"^@", bib, re.M).start()
        bib = bib[:header_end] + "\n\n".join(entries) + "\n\n" + bib[header_end:]
    bib, marks = apply_equal_marks(bib, papers)
    report += marks
    if (entries or marks) and not args.dry_run:
        open(BIB, "w", encoding="utf-8").write(bib)

    summary = f"### Google Scholar sync: {len(new)} new paper(s), {len(marks)} co-first update(s)\n" + "\n".join(report) + "\n"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(summary)
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"added={len(entries)}\nchanged={len(entries) + len(marks)}\n")


if __name__ == "__main__":
    main()
