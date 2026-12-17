"""Build the static reader site for GitHub Pages.

  python scripts/build_site.py [--vol 1932,1933a] [--out site]
  python3 -m http.server 8000 -d site          # preview at http://localhost:8000/

For every volume with a tei/schuck-<vol>.xml:
  site/data/schuck-<vol>.xml   the TEI, with <graphic> pointing at the web images
  site/img/<vol>/pNNNN.webp    the page images referenced by a <pb> (binding/scan images are
                               left out), 1200 px wide, WebP q70 (~150 KB; the whole edition
                               must stay under GitHub Pages' 1 GB site limit)
plus site/data/volumes.json, site/data/release.json (the version, from VERSION), site/data/manuscripts.json (the cited manuscripts and archive volumes),
site/data/literature.json (the printed works cited, from tei/literature.xml), site/epub/schuck-<vol>.epub (scripts/to_epub.py, rebuilt when
the TEI is newer) and the app files from web/reader/. Images are only rebuilt
when missing. In the site TEI the margin notes get xml:id sn<k> (document order); volumes.json
lists each chapter's printed TOC topics from data/structure/<vol>-toc.json (scripts/toc.py),
with "note": k where the topic was matched to sidenote k. The site is published from its own branch (gh-pages), so the images never
enter the main branch.
"""
import argparse
import json
import re
import shutil

from lxml import etree
from PIL import Image

from common import REPO_URL, ROOT, SITE_URL, VOLUMES, img_path, release
from concordance import citations, group, merged, read_tsv, records, tei_vols

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
WIDTH, QUALITY = 1200, 70


def web_image(vol, idx, out):
    dst = out / "img" / vol / f"p{idx:04d}.webp"
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(img_path(vol, idx)) as im:
            h = round(im.height * WIDTH / im.width)
            im.convert("RGB").resize((WIDTH, h), Image.LANCZOS).save(dst, "WEBP", quality=QUALITY, method=6)
    with Image.open(dst) as im:
        return dst, im.size


def build_volume(vol, out):
    t = etree.parse(str(ROOT / "tei" / f"schuck-{vol}.xml"))
    used = {pb.get("facs")[1:] for pb in t.iter(f"{TEI}pb") if pb.get("facs")}
    for s in list(t.iter(f"{TEI}surface")):
        sid = s.get(XML_ID)
        if sid not in used:              # binding, scan target, duplicates: not published
            s.getparent().remove(s)
            continue
        idx = int(sid.rsplit("-", 1)[1])
        dst, (w, h) = web_image(vol, idx, out)
        s.set("lrx", str(w))
        s.set("lry", str(h))
        g = s.find(f"{TEI}graphic")
        g.set("url", f"img/{vol}/{dst.name}")
        g.set("width", f"{w}px")
        g.set("height", f"{h}px")
    # sidenotes get ids in document order, as toc.py numbers them, so the reader's TOC can link to them
    for k, n in enumerate(x for x in t.iter(f"{TEI}note") if x.get("place") == "margin"):
        n.set(XML_ID, f"sn{k}")
    (out / "data").mkdir(parents=True, exist_ok=True)
    t.write(str(out / "data" / f"schuck-{vol}.xml"), encoding="UTF-8", xml_declaration=True)
    struct = json.loads((ROOT / "data" / "structure" / f"{vol}.json").read_text())
    titles = [c["title"] for c in struct["chapters"]]   # proper case, from the table of contents
    chapters = []
    for d in t.iter(f"{TEI}div"):
        if d.get("type") == "chapter":
            head = d.find(f"{TEI}head")
            pb = d.find(f".//{TEI}pb")
            title = re.sub(r"\s+", " ", "".join(head.itertext())).strip(" .") if head is not None else ""
            k = int(d.get("n")) - 1
            chapters.append({"n": d.get("n"), "title": titles[k] if k < len(titles) else title,
                             "page": pb.get("n") if pb is not None else None})
    tocf = ROOT / "data" / "structure" / f"{vol}-toc.json"     # scripts/toc.py: the printed TOC's topics
    if tocf.exists():
        toc = json.loads(tocf.read_text())
        if len(toc) != len(chapters):
            raise SystemExit(f"{vol}: {len(toc)} chapters in {tocf.name}, {len(chapters)} in the TEI")
        for c, tc in zip(chapters, toc):
            c["topics"] = [{k: tp[k] for k in ("topic", "page", "note") if k in tp} for tp in tc["topics"]]
    resp = [pb.get("resp") for pb in t.iter(f"{TEI}pb")]
    return {"vol": vol, "part": VOLUMES[vol]["part"], "year": VOLUMES[vol]["year"],
            "file": f"data/schuck-{vol}.xml", "chapters": chapters, "pages": len(used),
            "verified_pages": resp.count("#gt")}


def build_register(vols, out):
    """site/data/register.json for the reader: the entries of tei/register.xml with their
    identifiers and mention counts per volume (so lists work without loading every volume)."""
    src = ROOT / "tei" / "register.xml"
    if not src.exists():
        return None
    shutil.copy2(src, out / "data" / "register.xml")
    counts = {}
    for v in vols:
        t = etree.parse(str(ROOT / "tei" / f"schuck-{v}.xml"))
        for tag in ("persName", "placeName"):
            for e in t.iter(f"{TEI}{tag}"):
                ref = (e.get("ref") or "").split("#")[-1]
                if ref:
                    counts.setdefault(ref, {}).setdefault(v, 0)
                    counts[ref][v] += 1
    r = etree.parse(str(src))
    res = {"persons": [], "places": []}
    for kind, tag, name in (("persons", "person", "persName"), ("places", "place", "placeName")):
        for e in r.iter(f"{TEI}{tag}"):
            eid = e.get(XML_ID)
            item = {"id": eid, "name": "".join(e.find(f"{TEI}{name}").itertext()), "counts": counts.get(eid, {})}
            for k, child in (("birth", "birth"), ("death", "death")):
                c = e.find(f"{TEI}{child}")
                if c is not None:
                    item[k] = c.get("when")
            note = e.find(f"{TEI}note")
            if note is not None:
                item["desc"] = note.text
            ids = {i.get("type"): i.text for i in e.iter(f"{TEI}idno")}
            if ids:
                item["ids"] = ids
            if item["counts"]:
                res[kind].append(item)
    (out / "data" / "register.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    return res


def build_literature(vols, out):
    """site/data/literature.json for Litteratur: the works of tei/literature.xml (scripts/literature.py) cited in
    these volumes, with the number of citations per volume; the TEI list goes to site/data/ too."""
    src = ROOT / "tei" / "literature.xml"
    if not src.exists():
        return None
    shutil.copy2(src, out / "data" / "literature.xml")
    counts = {}
    for v in vols:
        t = etree.parse(str(ROOT / "tei" / f"schuck-{v}.xml"))
        for e in t.iter(f"{TEI}bibl"):
            if e.get("type") == "literature" and e.get("corresp"):
                c = counts.setdefault(e.get("corresp").split("#")[-1], {})
                c[v] = c.get(v, 0) + 1
    res = []
    for b in etree.parse(str(src)).iter(f"{TEI}bibl"):
        wid = b.get(XML_ID)
        if wid not in counts:
            continue
        item = {"id": wid, "counts": counts[wid]}
        for k, tag in (("author", "author"), ("title", "title"), ("place", "pubPlace"), ("year", "date"), ("note", "note")):
            e = b.find(f"{TEI}{tag}")
            if e is not None and e.text:
                item[k] = e.text
        if "author" not in item and "title" not in item:       # not identified: the work as Schück cites it
            item["title"] = re.sub(r"\s+", " ", b.text or "").strip()
        if b.get("cert") == "low":
            item["low"] = True
        ids = {"Libris" if i.get("type") == "libris" else "Länk": i.text for i in b.iter(f"{TEI}idno")}
        if ids:
            item["ids"] = ids
        res.append(item)
    (out / "data" / "literature.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    return res


def build_sources(vols, out):
    """site/data/sources.json for Källor: the concordance's rows (data/sources/concordance.tsv, the editor's file,
    refreshed from this TEI as scripts/concordance.py would) and, per volume, each source citation's repository
    and rows, in document order (the reader numbers its <bibl type="source"> the same way). A row with same_as is listed under that row. Always all volumes: rows count every one."""
    recs = records()
    old = read_tsv()
    rows, assign = group(citations(tei_vols()), recs, old)
    file = merged(rows, recs, old)

    def target(rid, seen=()):
        to = (file.get(rid) or {}).get("same_as", "").strip()
        return target(to, seen + (rid,)) if to and to in file and to not in seen else rid
    keep = ("repository", "shelfmark", "printed", "holder", "modern_shelfmark", "url", "title", "note")
    res = {"rows": {rid: {k: r[k] for k in keep if r.get(k)} for rid, r in file.items() if target(rid) == rid},
           "alias": {rid: target(rid) for rid in file if target(rid) != rid},
           "cites": {v: [[repo, list(dict.fromkeys(target(i) for i in ids))] for repo, ids in assign[v]]
                     for v in assign}}
    for rid, to in res["alias"].items():          # a merged row's printed forms are listed with its target's
        res["rows"][to]["printed"] = " | ".join(filter(None, (res["rows"][to].get("printed"), file[rid]["printed"])))
    (out / "data" / "sources.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    return res


def build_manuscripts(vols, out):
    """site/data/manuscripts.json for the reader's manuscript cards: every record a source citation links to
    (@corresp of bibl and idno), with what data/sources/manuscripta.tsv and riksarkivet.tsv know about it and
    the number of citations per volume."""
    counts = {}
    for v in vols:
        t = etree.parse(str(ROOT / "tei" / f"schuck-{v}.xml"))
        for tag in ("bibl", "idno"):
            for e in t.iter(f"{TEI}{tag}"):
                if e.get("corresp") and e.get("type") != "literature":
                    counts.setdefault(e.get("corresp"), {}).setdefault(v, 0)
                    counts[e.get("corresp")][v] += 1
    recs = records()
    res = {url: recs[url] for url in counts if url in recs}
    for url, c in counts.items():
        res.setdefault(url, {})["counts"] = c
    (out / "data" / "manuscripts.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vol", default="")
    ap.add_argument("--out", default=str(ROOT / "site"))
    a = ap.parse_args()
    out = ROOT / a.out if not a.out.startswith("/") else __import__("pathlib").Path(a.out)
    vols = a.vol.split(",") if a.vol else [v for v in VOLUMES if (ROOT / "tei" / f"schuck-{v}.xml").exists()]
    out.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "web" / "reader").iterdir():
        if f.is_file():
            shutil.copy2(f, out / f.name)
    (out / ".nojekyll").write_text("")
    meta = [build_volume(v, out) for v in vols]
    from to_epub import Book                       # one EPUB per volume, rebuilt when the TEI is newer
    for m in meta:
        ep = out / "epub" / f"schuck-{m['vol']}.epub"
        tei = ROOT / "tei" / f"schuck-{m['vol']}.xml"
        if not ep.exists() or ep.stat().st_mtime < tei.stat().st_mtime:
            b = Book(m["vol"])
            b.build()
            b.write(ep)
        m["epub"] = f"epub/{ep.name}"
        m["epub_mb"] = round(ep.stat().st_size / 1e6, 1)
    (out / "data" / "volumes.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    version, vdate = release()                     # the Om page: the release this build is, with its downloads
    (out / "data" / "release.json").write_text(json.dumps(
        {"version": version, "date": vdate, "site": SITE_URL, "url": f"{REPO_URL}/releases/tag/v{version}" if version else None,
         "changelog": f"{REPO_URL}/blob/main/CHANGELOG.md"}, ensure_ascii=False))
    reg = build_register(vols, out)
    if reg:
        print(f"register: {len(reg['persons'])} persons, {len(reg['places'])} places")
    lit = build_literature(vols, out)
    if lit is not None:
        print(f"literature: {len(lit)} works, {sum(sum(w['counts'].values()) for w in lit)} citations")
    mss = build_manuscripts(vols, out)
    conc = build_sources(vols, out)
    print(f"manuscripts: {len(mss)} records cited, {sum(1 for m in mss.values() if 'holder' not in m)} without metadata")
    print(f"sources: {len(conc['rows'])} shelfmarks in the concordance")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    for m in meta:
        print(f"{m['vol']} ({m['part']}): {m['pages']} pages, {len(m['chapters'])} chapters, {m['verified_pages']} verified")
    print(f"-> {out}  ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
