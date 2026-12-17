#!/usr/bin/env python3
"""Add newly published papers from _bibliography/papers.bib to the CV (cv/resume/writing.tex).

Runs after scholar_sync.py. The CV publication list is curated by hand, so this only ever
ADDS entries, never edits or removes existing ones:
  - a bib entry is added if it is formally published (not an arXiv/misc preprint),
    its title is not already in writing.tex, and it is not listed under `cv_titles`
    in _data/scholar_ignore.yml;
  - it goes to the top of its year block (a new year block is created if needed);
  - all "[n]" numbers of the published list are then renumbered in order.

Usage:
  python3 scripts/cv_sync.py            # update writing.tex
  python3 scripts/cv_sync.py --dry-run  # only report
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scholar_sync import BIB, ROOT, parse_bibtex, similar  # noqa: E402

WRITING = os.path.join(ROOT, "cv", "resume", "writing.tex")
IGNORE = os.path.join(ROOT, "_data", "scholar_ignore.yml")
SELF = ("chen", "shiqi")
YEAR_HDR = "% ===================== {} ====================="
MANUSCRIPTS = "%\tMANUSCRIPTS IN SUBMISSION"


def bib_entries():
    text = open(BIB, encoding="utf-8").read()
    starts = [m.start() for m in re.finditer(r"(?m)^@\w+\s*\{", text)] + [len(text)]
    out = []
    for a, b in zip(starts, starts[1:]):
        kind, key, fields = parse_bibtex(text[a:b])
        fd = {}
        for n, v in fields:
            fd.setdefault(n, v)
        out.append((kind, key, fd))
    return out


def cv_ignore_titles():
    titles, section = [], None
    if not os.path.exists(IGNORE):
        return titles
    for line in open(IGNORE, encoding="utf-8"):
        m = re.match(r"^(\w+):", line)
        if m:
            section = m.group(1)
            continue
        m = re.match(r"\s*-\s*(\"(.*?)\"|'(.*?)'|([^#]*?))\s*(#.*)?$", line)
        if section == "cv_titles" and m:
            val = (m.group(2) or m.group(3) or m.group(4) or "").strip()
            if val:
                titles.append(val)
    return titles


def cv_titles(tex):
    titles = []
    for m in re.finditer(r"\\cventry\s*\n\s*\{.*\}\s*\n\s*\{(.*)\}\s*\n", tex):
        t = m.group(1)
        t = re.sub(r"^\\uclahl\{(.*)\}$", r"\1", t.strip())
        t = re.sub(r"^\[[^\]]+\]\s*", "", t)
        titles.append(t)
    return titles


def is_preprint(kind, fd):
    venue = (fd.get("journal") or fd.get("booktitle") or "").lower()
    return kind in ("misc", "unpublished") or fd.get("abbr", "").lower() == "arxiv" or "arxiv" in venue


def fmt_authors(fd):
    equal = {int(x) for x in re.findall(r"\d+", fd.get("equal", ""))}
    names, self_equal = [], False
    for i, a in enumerate([x.strip() for x in re.split(r"\s+and\s+", fd.get("author", "")) if x.strip()], 1):
        a = a.replace("{", "").replace("}", "")
        star = "*" in a
        a = a.replace("*", "").strip()
        if "," in a:
            last, first = [p.strip() for p in a.split(",", 1)]
            name = f"{first} {last}"
        else:
            name = a
        parts = name.lower().split()
        is_self = len(parts) >= 2 and parts[-1] == SELF[0] and parts[0] == SELF[1]
        mark = ("†" if i in equal else "") + ("*" if star else "")
        if is_self:
            self_equal = i in equal
            names.append(rf"\textbf{{{name}{mark}}}")
        else:
            names.append(name + mark)
    if len(names) > 2:
        s = ", ".join(names[:-1]) + ", and " + names[-1]
    else:
        s = " and ".join(names)
    return s, self_equal


def make_entry(fd):
    authors, self_equal = fmt_authors(fd)
    venue = fd.get("journal") or fd.get("booktitle") or ""
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", fd.get("doi", ""))
    link = f"https://doi.org/{doi}" if doi else fd.get("url", "")
    venue_tex = rf"\href{{{link}}}{{{venue}}}" if link else venue
    items = "      \\item {†co-first author.}\n" if self_equal else ""
    return (
        "\\cventry\n"
        f"  {{{authors}}}\n"
        f"  {{[0] {fd.get('title', '').strip()}}}\n"
        f"  {{{venue_tex}}}\n"
        f"  {{{fd.get('year', '')}}}\n"
        "  {\n"
        "    \\begin{cvitems}\n"
        f"{items}"
        "    \\end{cvitems}\n"
        "  }\n\n"
    )


def insert(tex, year, entry):
    hdr = YEAR_HDR.format(year)
    if hdr in tex:
        i = tex.index(hdr) + len(hdr) + 1
        while tex[i] == "\n":
            i += 1
        return tex[:i] + entry + tex[i:]
    # new year block: before the first older year block, else before the closing \end{cventries}
    years = [(int(m.group(1)), m.start()) for m in re.finditer(r"% =+ (\d{4}) =+", tex)]
    older = [pos for y, pos in years if y < int(year)]
    pos = older[0] if older else tex.index("\\end{cventries}")
    return tex[:pos] + hdr + "\n" + entry + tex[pos:]


def renumber(tex):
    cut = tex.find(MANUSCRIPTS)
    head, tail = (tex[:cut], tex[cut:]) if cut >= 0 else (tex, "")
    n = 0

    def repl(m):
        nonlocal n
        n += 1
        return f"{m.group(1)}[{n}] "

    head = re.sub(r"(\n\s*\{(?:\\uclahl\{)?)\[\d+\]\s", repl, head)
    return head + tail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    tex = open(WRITING, encoding="utf-8").read()
    have = cv_titles(tex) + cv_ignore_titles()
    added = []
    # papers.bib is newest-first; insert oldest first so each year block ends up newest-first
    for kind, key, fd in reversed(bib_entries()):
        title = fd.get("title", "")
        if not title or is_preprint(kind, fd) or any(similar(title, t) for t in have):
            continue
        tex = insert(tex, fd.get("year", ""), make_entry(fd))
        have.append(title)
        added.append(f"- {fd.get('year')} {title}")
    if added:
        tex = renumber(tex)
        if not args.dry_run:
            open(WRITING, "w", encoding="utf-8").write(tex)

    summary = f"### CV sync: {len(added)} paper(s) added to cv/resume/writing.tex\n" + "\n".join(added) + "\n"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(summary)


if __name__ == "__main__":
    main()
