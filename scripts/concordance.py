"""Concordance of the shelfmarks Schück cites: his references beside today's holder, shelfmark and record.

  python scripts/concordance.py     -> data/sources/concordance.tsv   (always all volumes)

One row per shelfmark, per repository as Schück names it (K. B., R. A., U. B. ...). Every <bibl type="source">
in the TEI is read; each <idno type="shelfmark"> in it is one shelfmark, and a citation linked to a volume
without naming a shelfmark (bibl/@corresp: the academy's minutes, a De la Gardie volume) is one too.

Grouping:
  - a shelfmark linked to a record (manuscripta.se, Riksarkivet) is one row per record, however printed
  - otherwise by its normalised form: "sign." and "Gahm" dropped, dates and pages cut off ("sign. U 113.
    Ur Böckmans samling" -> "U 113", "Aa 11. fol. 123 verso" -> "Aa 11"), spelt as manuscripta.se spells
    ("F c. 2" -> "Fc 2", "Ab. 4" -> "Ab 4", "M 11,5" -> "M 11, 5"); a bare number continues the shelfmark
    before it ("F c. 1, 2" -> "Fc 2"); "vol. 71" keeps the collection printed before it ("Palmskiöld vol. 71")
  - an unlinked shelfmark spelt like a linked one in the same repository joins the linked row
  - a misprint (TEI choice/sic/corr, data/sources/corrections.tsv) is grouped under the corrected shelfmark;
    its printed form is listed with "[sic]"

The file is the editor's. A rerun rewrites only the columns marked (auto) below, adds rows for new
shelfmarks, and keeps every row the editor has filled in, also when no citation is left for it.

  id                (auto) repository code | record URL or normalised shelfmark; do not edit
  repository        (auto) the repository as Schück names it
  shelfmark         (auto) the shelfmark, normalised; a record on manuscripta.se: its shelfmark there
  printed           (auto) Schück's references, most frequent first, with their count: "U. B. Gahm sign. U 112 (25)"
  citations         (auto) number of citations
  volumes           (auto) citations per volume: "II 12 · III 7"
  holder            today's holder ("Riksarkivet, De la Gardieska samlingen")
  modern_shelfmark  today's shelfmark or reference code ("SE/RA/720222/01/C/IX/E 1626")
  url               the record (manuscripta.se, Riksarkivet, a library catalogue); on an unlinked row also the link
                    scripts/to_tei.py writes on the shelfmark in the text (rerun it for the row's volumes)
  title             the record's title
  same_as           the id of another row: this row's citations are listed under that one (spelling variants
                    the rules keep apart, "C XVII. 1" / "CXVII. 1")
  note              anything for the next reader

holder, modern_shelfmark, url and title are filled from data/sources/manuscripta.tsv and riksarkivet.tsv when
the row is linked and the cell is empty; an editor's value is never overwritten (empty a cell to refill it).
The reader's Källor (list and concordance) is built from this file by scripts/build_site.py.
"""
import argparse
import csv
import re
from collections import Counter

from lxml import etree

from common import ROOT, VOLUMES

TEI = "{http://www.tei-c.org/ns/1.0}"
OUT = ROOT / "data" / "sources" / "concordance.tsv"
COLUMNS = ["id", "repository", "shelfmark", "printed", "citations", "volumes",
           "holder", "modern_shelfmark", "url", "title", "same_as", "note"]
AUTO = {"id", "repository", "shelfmark", "printed", "citations", "volumes"}
EDITOR = [c for c in COLUMNS if c not in AUTO]

# the repository a citation names (its <orgName>): (pattern, code for the id, label)
REPOS = [(r"^(R\. ?A\.|Riksarkiv)", "RA", "Riksarkivet (R. A.)"),
         (r"^(K\. ?B\.|Kungl\. ?bibl)", "KB", "Kungl. biblioteket (K. B.)"),
         (r"^(U\. ?U\. ?B\.|U\. ?B\.|Ups)", "UB", "Uppsala universitetsbibliotek (U. B.)"),
         (r"^V\. ?H\. ?A\. ?A\.", "VHAA", "V. H. A. A.")]
REPO_IN_TEXT = r"\b(R\. ?A\.|K\. ?B\.|U\. ?U\. ?B\.|U\. ?B\.|V\. ?H\. ?A\. ?A\.)"
HOLDER = {"KB": "Kungl. biblioteket", "UUB": "Uppsala universitetsbibliotek", "RAA": "Riksantikvarieämbetet, ATA"}
ARCHIVE = {"kanslikollegium": "Riksarkivet, Kanslikollegium, Inkomna skrivelser",
           "delagardie": "Riksarkivet, De la Gardieska samlingen"}


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def repository(org):
    for pat, code, label in REPOS:
        if re.match(pat, org):
            return code, label
    return (org or "Övriga"), (org or "Övriga")


def records():
    """Every record of data/sources/manuscripta.tsv and riksarkivet.tsv: url -> holder, shelfmark, title, date, images."""
    res = {}
    with (ROOT / "data" / "sources" / "manuscripta.tsv").open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            res[r["url"]] = {"holder": HOLDER.get(r["holder"], r["holder"]), "shelfmark": r["shelfmark"],
                             "title": r.get("title", ""), "date": r["date"], "manifest": r["manifest"],
                             "images": int(r["images"] or 0) if r["manifest"] else 0}
    with (ROOT / "data" / "sources" / "riksarkivet.tsv").open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if not r["url"]:                # a volume not found in the catalogue
                continue
            res[r["url"]] = {"holder": ARCHIVE.get(r["archive"], "Riksarkivet"), "shelfmark": r["referenceCode"],
                             "title": r["note"], "date": r["date"].replace(" - ", "–"), "manifest": r.get("manifest", "")}
    return res


def trim_mark(t):
    t = norm(t)
    t = re.sub(r"\.\s+[A-ZÅÄÖ].*$", "", t)                                  # ". Den 16 januari", ". Ur Böckmans samling"
    t = re.sub(r"(\d\s?[a-z]?)\.?\s+(pag|fol|sid|s|n:r|nr|ur)\b.*$", r"\1", t)   # "Aa 11. fol. 123 verso", "U 112 ur …"
    t = re.sub(r"\s+(den|d\.|och)\s.*$", "", t)
    t = re.sub(r"\s+\d{1,2}\s+[a-zåäö]+\.?\s+\d{4}.*$", "", t)              # "den 6 mars 1778", "14 juni 1757"
    return re.sub(r"[.,;]+$", "", t)


def norm_mark(t):
    """One spelling per shelfmark, as manuscripta.se writes them: "F c. 2" -> "Fc 2", "Ab. 4" -> "Ab 4"."""
    t = re.sub(r"\b([A-Z])\.?\s+([a-z])\.?(?=\s)", r"\1\2", t)
    t = re.sub(r"\b([A-Z][a-z]?)\.\s*(?=\d)", r"\1 ", t)
    return re.sub(r",(?=\d)", ", ", t)


def mark_key(s):
    return re.sub(r"\s+", " ", re.sub(r"[.,:]", " ", s.lower())).strip()


def plain(e):
    """Text of a citation as the reader shows it: the corrected reading of a misprint."""
    out = []

    def walk(n):
        if n.tag == f"{TEI}sic":
            return
        out.append(n.text or "")
        for c in n:
            walk(c)
            out.append(c.tail or "")
    walk(e)
    return norm("".join(out))


def shelfmarks(bibl):
    """The shelfmarks a citation names: [(org, url, text, printed, sic)]; org: the repository named last before
    the shelfmark ("U. B. Gahm sign. U 121, saknas R. A. … sign. E IV. 9"), text normalised, printed as in the book."""
    out = []
    first = bibl.find(f".//{TEI}orgName")
    st = {"before": "", "all": "", "prev": "", "org": norm("".join(first.itertext())) if first is not None else ""}

    def split(el):
        m = re.match(r"^((?:sign\.?\s*)?(?:Gahm\s+)?)(.*)$", norm("".join(el.itertext())), re.I)
        return m.group(1), m.group(2)

    def mark(idno, sic=None):
        _, body = split(idno)
        pre, pbody = split(sic if sic is not None else idno)
        t = norm_mark(trim_mark(body))
        m = re.match(r"^(.*\D)\d+\s?[a-z]?$", st["prev"])
        if re.fullmatch(r"\d+\s?[a-z]?", t) and m:
            t = m.group(1) + t
        if re.match(r"vol\b", t):
            p = re.sub(r"\d{4}\s*[—–-]\s*\d{4}", "", norm(st["before"]))
            p = re.sub(r"[\s,;]+$", "", p).strip()
            if p:
                t = f"{p} {t}"
        if t:
            out.append((st["org"], idno.get("corresp") or "", t, norm(st["all"] + pre + trim_mark(pbody)), sic is not None))
        st["prev"], st["before"] = t, ""
        st["all"] += "".join((sic if sic is not None else idno).itertext())

    def text(s):
        st["before"] += s or ""
        st["all"] += s or ""
        for m in re.finditer(REPO_IN_TEXT, s or ""):     # a repository named in the text, not tagged: "… saknas R. A. …"
            st["org"] = m.group(0)

    def walk(n):
        for c in n:
            if c.tag == f"{TEI}idno":
                mark(c)
            elif c.tag == f"{TEI}choice":           # a misprint: grouped as corrected, printed as Schück has it
                corr, sic = c.find(f"{TEI}corr/{TEI}idno"), c.find(f"{TEI}sic/{TEI}idno")
                if corr is not None:
                    mark(corr, sic)
                elif (cc := c.find(f"{TEI}corr")) is not None:
                    text(cc.text)
                    walk(cc)
            elif c.tag == f"{TEI}orgName":
                st["all"] += "".join(c.itertext())
                st["org"] = norm("".join(c.itertext()))
            elif c.tag != f"{TEI}sic" and isinstance(c.tag, str):
                text(c.text)
                walk(c)
            text(c.tail)

    text(bibl.text)
    walk(bibl)
    if not out and bibl.get("corresp"):
        printed = re.sub(r"[\s,]*\b([Dd]en\s+)?\d.*$", "", plain(bibl))     # the series: "Prot.", not each date
        out.append((st["org"], bibl.get("corresp"), "", printed, False))
    return out


def row_key(org, shelf):
    """The row of a shelfmark as to_tei.py sees it, a repository and an <idno>'s text: "V. H. A. A.",
    "sign. Aa 11. fol. 123 verso" -> "VHAA|aa 11". (shelfmarks() also continues a bare number from the one
    before it and keeps "vol." with its collection; those are not matched here.)"""
    body = re.sub(r"^(?:sign\.?\s*)?(?:Gahm\s+)?", "", norm(shelf), flags=re.I)
    return f"{repository(norm(org))[0]}|{mark_key(norm_mark(trim_mark(body)))}"


def editor_links(old=None, recs=None):
    """The records an editor has given to unlinked shelfmarks, for to_tei.py: {row id: (url, IIIF manifest or "")}.
    A row with same_as takes its target's record."""
    old = read_tsv() if old is None else old
    recs = records() if recs is None else recs

    def url_of(rid, seen=()):
        r = old.get(rid) or {}
        to = r.get("same_as", "").strip()
        return url_of(to, seen + (rid,)) if to and to in old and to not in seen else r.get("url", "").strip()
    out = {}
    for rid in old:
        if not rid.split("|", 1)[1].startswith("http") and (url := url_of(rid)):
            out[rid] = (url, (recs.get(url) or {}).get("manifest", ""))
    return out


def label_of(url, text, recs):
    """A shelfmark's label: a manuscripta.se record's own shelfmark, else as printed, else the record's volume
    number (the last part of a Riksarkivet reference code: "E 1626"), else its title."""
    r = recs.get(url) or {}
    if r.get("shelfmark") and "manuscripta.se" in url:
        return r["shelfmark"]
    t = text or r.get("shelfmark", "").split("/")[-1] or r.get("title", "") or url
    return t if len(t) <= 80 else t[:80] + " …"


def tei_vols():
    """All volumes: a run over some would drop the others' rows."""
    return [v for v in VOLUMES if (ROOT / "tei" / f"schuck-{v}.xml").exists()]


def citations(vols):
    """Every source citation, in document order per volume: vol -> [(repository it opens with, [shelfmarks])]."""
    res = {}
    for v in vols:
        t = etree.parse(str(ROOT / "tei" / f"schuck-{v}.xml"))
        res[v] = [(norm("".join(o.itertext())) if (o := b.find(f".//{TEI}orgName")) is not None else "", shelfmarks(b))
                  for b in t.iter(f"{TEI}bibl") if b.get("type") == "source"]
    return res


def group(cites, recs, old=None):
    """Rows and each citation's repository and rows: ({id: row}, vol -> [(repository, [id, ...]) per citation]).
    old: the file's rows. A shelfmark the editor linked there (to_tei.py writes the link into the TEI) stays in
    its row, under Schück's shelfmark."""
    old = old or {}
    canon = {}                              # (repo, normalised label) -> url of a linked shelfmark spelt so
    for v, cs in cites.items():
        for _, marks in cs:
            for org, url, text, _, _ in marks:
                if url:
                    canon[(repository(org)[0], mark_key(label_of(url, text, recs)))] = url
    rows, assign = {}, {}
    for v, cs in cites.items():
        assign[v] = []
        for corg, marks in cs:
            ids = []
            for org, url, text, printed, sic in marks:
                code, repo = repository(org)
                label = label_of(url, text, recs)
                key = url or canon.get((code, mark_key(label))) or mark_key(label)
                rid = f"{code}|{key}"
                own = f"{code}|{mark_key(text)}"
                if url and text and (old.get(own) or {}).get("url", "").strip() == url:
                    rid, label = own, text
                r = rows.setdefault(rid, {"id": rid, "code": code, "repository": repo, "labels": Counter(),
                                          "printed": Counter(), "url": "", "vols": Counter(), "n": 0})
                r["labels"][label] += 1
                r["printed"][printed + (" [sic]" if sic else "")] += 1
                r["url"] = r["url"] or url
                if rid not in ids:
                    ids.append(rid)
                    r["vols"][v] += 1
                    r["n"] += 1
            assign[v].append((repository(corg)[1], ids))
    for r in rows.values():
        rec = recs.get(r["url"]) or {}
        r["shelfmark"] = (rec["shelfmark"] if "manuscripta.se" in r["url"] and rec.get("shelfmark")
                          and r["id"].split("|", 1)[1].startswith("http")
                          else r["labels"].most_common(1)[0][0])
    return rows, assign


def read_tsv(path=OUT):
    if not path.exists():
        return {}
    with path.open() as fh:
        return {r["id"]: r for r in csv.DictReader(fh, delimiter="\t")}


def merged(rows, recs, old):
    """The file's rows: the auto columns from this run, the editor's columns kept, empty ones filled from the
    record; rows the editor filled in are kept when no citation is left for them."""
    out = {}
    for rid, r in rows.items():
        rec = recs.get(r["url"]) or {}
        prev = old.get(rid, {})
        row = {"id": rid, "repository": r["repository"], "shelfmark": r["shelfmark"],
               "printed": " | ".join(f"{p} ({n})" for p, n in r["printed"].most_common()),
               "citations": str(r["n"]),
               "volumes": " · ".join(f"{VOLUMES[v]['part']} {n}" for v, n in r["vols"].items())}
        auto = {"holder": rec.get("holder", ""), "modern_shelfmark": rec.get("shelfmark", ""),
                "url": r["url"], "title": rec.get("title", ""), "same_as": "", "note": ""}
        for c in EDITOR:
            row[c] = prev.get(c) or auto[c]
        out[rid] = row
    for rid, prev in old.items():       # no citation left: kept if the editor wrote in it
        linked = rid.split("|", 1)[1].startswith("http")      # (a linked row's record columns are filled by the run)
        if rid not in out and (prev.get("same_as") or prev.get("note") or
                               not linked and any(prev.get(c) for c in ("holder", "modern_shelfmark", "url", "title"))):
            out[rid] = {**prev, "citations": "0", "volumes": ""}
    return out


def order(rows):
    """Repositories by number of citations, shelfmarks in natural order within each."""
    size = Counter()
    for r in rows.values():
        size[r["repository"]] += int(r["citations"] or 0)
    nat = lambda s: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", s)]
    return sorted(rows.values(), key=lambda r: (-size[r["repository"]], r["repository"], nat(r["shelfmark"])))


def main():
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args()
    vols = tei_vols()
    recs = records()
    old = read_tsv()
    rows, _ = group(citations(vols), recs, old)
    out = merged(rows, recs, old)
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(order(out))
    linked = sum(1 for r in out.values() if r["url"])
    print(f"{len(out)} shelfmarks ({linked} with a record, {sum(1 for r in out.values() if r['same_as'])} same_as); "
          f"{len(set(out) - set(old))} new, {len(set(old) - set(out))} gone -> {OUT}")


if __name__ == "__main__":
    main()
