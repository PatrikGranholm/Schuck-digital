"""The printed works Schück cites as his sources: candidates in the text, and the list of works, for an editor.

  python scripts/literature.py               -> data/sources/literature-<vol>.tsv (every volume), literature.tsv
  python scripts/literature.py --vol 1933a   -> that volume's candidates; literature.tsv from all candidate files

Only works cited as sources: a work Schück discusses as part of the history ("Schefferus utgav … De orbibus
tribus aureis (1675)") is not a candidate. A year in brackets after a name or title in the running text, with
nothing else that marks a citation, is therefore left out.

Reads the TEI (running text and footnotes; not quotations, margin notes or the archival citations already
tagged as <bibl type="source">) and finds references by their cues:

  - Author: Title                 "Klemming: Ur en antecknares samlingar (1880—82) sid. 151"
  - Title (year)                  "Om codex argenteus (1928)"
  - a page reference              "… sid. 185, 187", "s. 17", "p. 12"
  - edited, printed, a journal    "utg. av Annerstedt", "tryckt i Gjörwells …", "i Fornvännen 1925"
  - someone's edition or work     "n:r 2 i Schlyters upplaga", "enligt Dals biografi", "se E. Vennbergs arbete: …"
  - a short reference             "Stiernman II 1806", "Gödel Bilaga 3", "Ups. Univ. Hist. II 2, 330"
  - a newspaper                   "Norrköpings Tidningar 14/11 1931"

"Author: Title" counts only where a citation can begin (the start of a footnote or parenthesis, after "se",
"jfr", "hos", "av", "i", "enligt", "och" or a comma), so "tillhört Rugman: Gautreks …" is not one. Two works in
one reference ("Klemming: … sid. 151 och Annerstedt: …") are two candidates.

The reference is the stretch of text around the cue: the parenthesis it stands in, else its clause (to the
previous ";", "." or the start, and to the next). Each candidate is classified:

  literature   a printed work; also a short reference to one cited before ("Gödel sid. 273", "Stiernman II s. 845")
  internal     a reference within the work ("förut sid. 456", "se I sid. 250", "I sid. 224")
  archive      an archival citation the source tagging missed ("R. A. Handlingar rörande Antikvitetskollegiet I")
  unclear      a cue without a recognisable work

and parsed into author, title, volume, year and pages where the pattern allows. Nothing is written to the TEI.
The review columns (verdict, work, note) are for the editor; a rerun keeps them for candidates whose text and
place are unchanged:

  verdict   empty: as classified; "nej": not a citation of a printed work (left out of the list of works);
            "ja": a citation also where the candidate is classified otherwise (give the work)
  work      the id of the work in literature.tsv the candidate cites, where auto_work is wrong
  note      anything for the next reader

The list of works, data/sources/literature.tsv: one row per work, from the literature candidates of all
volumes in document order. A candidate with author and title joins the work of that title (abbreviations
allowed: "Fornnorsk-isl. litteratur" = "Fornnorsk-isländsk litteratur") whose author agrees; one with only an
author ("Gödel sid. 268") the work by that author cited last before it, as Schück refers back; a journal
("Samlaren 1884 sid. 5") the journal. Columns:

  id          (auto) author's surname | title, normalised; do not edit
  xml_id      (auto) the work's id in tei/literature.xml, which the citations point to; kept once given
  label       (auto) the work as the reader names it until it is identified: its fullest citation without pages,
              volume or year ("Gödel: Fornnorsk-isländsk litteratur"), a journal's name ("Samlaren")
  author      (auto) the author as cited (or the editor: "utg. Annerstedt")
  title       (auto) the title as cited, most frequent form
  forms       (auto) Schück's references with their count, most frequent first
  citations   (auto) number of citations; volumes (auto) per volume: "I 12 · II 3"
  author_full, title_full, year, place   the work as an editor identifies it
  libris      the record (Libris, Litteraturbanken, a library catalogue)
  same_as     the id of another row: this row's citations are counted under that one
  note        anything for the next reader

A rerun rewrites the auto columns and keeps every row the editor has written in, also when no citation is
left for it.

The list in TEI, tei/literature.xml: a <listBibl> with one <bibl xml:id> per work (not those with same_as), the
editor's columns where filled in, else the label. scripts/to_tei.py marks up each citation
in the text as <bibl type="literature" corresp="literature.xml#<xml_id>"> (see marked()), so run this script
before to_tei.py when the review has changed. The candidates are read from the TEI with those elements as plain
text, so a rerun finds the same ones.
"""
import argparse
import csv
import re

from lxml import etree

from collections import Counter

from common import ROOT, VOLUMES

TEI = "{http://www.tei-c.org/ns/1.0}"
OUT = ROOT / "data" / "sources"
COLUMNS = ["id", "vol", "page", "where", "kind", "cue", "author", "title", "volume", "year", "pages", "text",
           "context", "auto_work", "verdict", "work", "note"]
WORKS = OUT / "literature.tsv"
WORK_COLUMNS = ["id", "xml_id", "label", "author", "title", "forms", "citations", "volumes",
                "author_full", "title_full", "year", "place", "libris", "same_as", "note"]
WORK_AUTO = {"id", "xml_id", "label", "author", "title", "forms", "citations", "volumes"}
LIST_TEI = ROOT / "tei" / "literature.xml"
REVIEW = ["verdict", "work", "note"]

PAGES = r"(?:sid\.|s\.|p\.|pag\.)\s?\d+(?:\s?(?:f+\.|ff\.))?(?:\s?[,—–-]\s?\d+(?:\s?f+\.)?)*"
YEAR = r"\((1[5-9]\d\d(?:\s?[—–-]\s?\d{2,4})?)\)"
NAME = r"[A-ZÅÄÖÉ][a-zåäöéüæø]+(?:[- ][A-ZÅÄÖ][a-zåäöéüæø]+)?"
AUTHOR = (rf"(?:(?:[A-ZÅÄÖ]\.\s?)+|{NAME}\s)?(?:von |af |de )?{NAME}(?:'s|s)?"
          rf"(?:\s(?:och|&)\s(?:[A-ZÅÄÖ]\.\s?)?(?:{NAME}\s)?{NAME})?")
# someone's edition or work, the name in the genitive: "i Schlyters upplaga", "enligt Dals biografi",
# "se E. Vennbergs uttömmande arbete: Johan Hadorphs resor"
WORK_OF = (rf"\b(?:enligt|se|i|jfr|hos)\s+(?:[\wåäö.]+\s){{0,2}}?({AUTHOR})(?<=s)\s+(?:[a-zåäö]+\s)?"
           r"(upplaga|uppl\.|utgåva|biografi|avhandling|arbete|edition)\b(?::\s+([^(;]+))?")
# a journal or series: the abbreviation "Handl." is one, the academy's "Handlingar(na)" and "Svenska akademien" as the
# history speaks of them are not
JOURNAL = (r"\b(?:[A-ZÅÄÖ][\w.]*\s)*?(?:[Tt]idskr(?:ift|\.)|Tidskrift|Handl\.|Samlaren|Fornvännen|[Åå]rsbok|Iduna|Skandia"
           r"|Arkiv för|Bidrag till|Meddelanden|Antiqvarisk|Annaler|Scriptores)")
# its volume or year right after it: "Fornvännen 1931", "Meddelanden IX", "Tidskr. 1889", "Iduna VIII"
JOURNAL_ISSUE = re.compile(JOURNAL + r"(?:\s[^\s.;,]+){0,5}?,?\s(?:1[6-9]\d\d\b|[IVXL]+\b|N\. ?F\.)")
CUES = [
    ("author:title", re.compile(rf"\b({AUTHOR}):\s+(?=[A-ZÅÄÖ0-9])")),
    ("year", re.compile(YEAR)),
    ("pages", re.compile(rf"(?<!\bv\. )\b{PAGES}")),          # not "d. v. s. 300 daler"
    ("edited", re.compile(r"\butg(?:\.|iven|ivna|ivet) (?:av|af)\s+[A-ZÅÄÖ]")),
    ("printed", re.compile(r"\b(?:av)?tryck(?:t|ta|es|ts)? (?:i|hos|av)\s+(?!Handlingarn[ae]\b)[A-ZÅÄÖ]")),   # not the academy's own
    ("work-of", re.compile(WORK_OF)),
    ("own-work", re.compile(r"\bi (?:ett annat|mitt) arbete,?\s+(?=[A-ZÅÄÖ])")),
    ("newspaper", re.compile(r"\b[A-ZÅÄÖ][a-zåäö]+s?\s(?:[A-ZÅÄÖ][a-zåäö]+\s)?Tidning(?:ar|en)?\s+\d{1,2}/\d{1,2}\s+1\d{3}")),
    ("journal", re.compile(JOURNAL)),
]
ARCHIVE = re.compile(r"\b(?:R\. ?A\.|V\. ?H\. ?A\. ?A\.|K\. ?B\.|U\. ?U\. ?B\.|U\. ?B\.|Riksarkivet|[Rr]egistratur"
                     r"|Palmskiöld|Örnhielmiana|[Kk]onsistorie(?:prot|arkiv)|[Kk]oncept|[Aa]vskrift|Antikvitetskoll\. Handl"
                     r"|Gahm|[Kk]anslersbre[vf]|universitets arkiv|Kammararkivet|samling sign\.)|⟨arkiv⟩")
# where "Author: Title" can begin
CITE_START = re.compile(r"(?:^|[(;,—]\s?|\b(?:[Ss]e|[Jj]fr|[Hh]ärom|hos|av|i|[Ee]nligt|vidare|även|och|samt|[Ss]e härom|"
                        r"[Ss]e vidare|[Oo]m (?:\w+ ){1,3}se)\s)$")
# short references without "sid.": "Stiernman II 1806", "Gödel Bilaga 3", "Ups. Univ. Hist. II 2, 330"
SHORT_BARE = re.compile(rf"^(?:se\s+|jfr\s+)?(?:{NAME}\s+[IVX]+(?:\s\d)?,?\s+\d{{1,4}}(?:\s?f+\.)?"
                        rf"|{NAME}\s+(?:Bil(?:aga|\.)|bil\.)\s*\d+"
                        r"|(?:[A-ZÅÄÖ][a-zåäö]*\.\s?){2,}[IVX]+(?:\s\d+)?,\s?\d+)\.?$")
# a short reference to a work cited before: "Gödel sid. 273", "Stiernman II s. 845"
SHORT = re.compile(rf"^(?:se\s+|jfr\s+|hos\s+)?({NAME})(?:\s+([IVX]+))?,?\s+{PAGES}\.?$")
# what is left of a reference within the work once its words are taken away: nothing
INTERNAL_WORDS = re.compile(rf"\b(?:se|jfr|här|förut|ovan|nedan|härnedan|del|och|även|samt)\b|\b[IVX]+\b|{PAGES}"
                            r"|\bf+\.|[,.;:()]", re.I)
SKIP_TAGS = {f"{TEI}{t}" for t in ("fw", "sic", "rdg", "figDesc")}


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def flatten(el, foot):
    """The text of a paragraph or footnote with its page breaks: (text, [(offset, page)]). Quotations are
    replaced by »…«, archival citations by ⟨arkiv⟩, margin notes and (in paragraphs) footnotes left out."""
    out, pages = [], []

    def add(s):
        out.append(s or "")

    def walk(n):
        for c in n:
            tag = c.tag
            if not isinstance(tag, str) or tag in SKIP_TAGS:
                pass
            elif tag == f"{TEI}pb":
                pages.append((sum(map(len, out)), c.get("n") or f"b{c.get('facs', '').split('-')[-1]}"))
            elif tag == f"{TEI}note" and (c.get("place") == "margin" or not foot):
                pass
            elif tag == f"{TEI}quote":
                add("»…«")
            elif tag == f"{TEI}bibl" and c.get("type") == "source":
                add("⟨arkiv⟩")
            else:
                add(c.text)
                walk(c)
            add(c.tail)
    add(el.text)
    walk(el)
    raw = "".join(out)
    # whitespace normalised, offsets of the page breaks kept approximately
    text = norm(raw)
    shift = len(raw) - len(raw.lstrip())
    return text, [(max(0, o - shift), p) for o, p in pages]


def units(vol):
    """(where, first page, text, [(offset, page)]) for every paragraph and footnote, in document order."""
    t = etree.parse(str(ROOT / "tei" / f"schuck-{vol}.xml"))
    body = t.find(f".//{TEI}body")
    page, fn = "", 0
    for el in body.iter(f"{TEI}pb", f"{TEI}p", f"{TEI}note"):
        if el.tag == f"{TEI}pb":
            page = el.get("n") or page
        elif el.tag == f"{TEI}p":
            text, pages = flatten(el, False)
            yield "text", page, text, pages
        elif el.get("place") == "foot":
            fn += 1
            text, pages = flatten(el, True)
            yield f"fotnot {el.get('n') or ''}".strip(), page, text, pages


def bounds(text, a, b):
    """The reference around text[a:b]: its parenthesis, else its clause."""
    depth, lo = 0, None
    for i in range(a - 1, -1, -1):
        if text[i] == ")":
            depth += 1
        elif text[i] == "(":
            if depth == 0:
                lo = i + 1
                break
            depth -= 1
    if lo is not None:
        depth, hi = 0, len(text)
        for i in range(b, len(text)):
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                if depth == 0:
                    hi = i
                    break
                depth -= 1
        if hi - lo < 300 and not (text[lo:hi].startswith("1") and len(text[lo:hi]) < 12):   # not "(1928)" alone
            return lo, hi
    return narrow(text, *clause(text, a, b), a, b)


BREAK = re.compile(r",\s|\s(?:och|samt|men|som|då|—)\s")


def narrow(text, lo, hi, a, b):
    """A long clause narrowed to the comma-separated part around the cue."""
    if hi - lo <= 160:
        return lo, hi
    for m in BREAK.finditer(text, lo, a):
        lo = m.end()
    m = BREAK.search(text, b, hi)
    return lo, (m.start() if m else hi)


def clause(text, a, b):
    # a clause: back to "; " or a sentence end (". " before a capital, not an abbreviation), forward likewise
    lo = 0
    for m in re.finditer(r";\s|[.!?]\s(?=[A-ZÅÄÖ»])|:\s(?=»)|»…«\s?", text[:a]):
        if not re.search(r"\b(?:[A-ZÅÄÖ]|sid|s|p|vol|uppl|utg|nr|n:r|ff?|jfr|t\. ?ex|bl\. ?a|d\. ?ä|ä|kgl|kungl|nya)\.\s$",
                         text[:m.end()], re.I):
            lo = m.end()
    m = re.compile(r";\s|\.\s(?=[A-ZÅÄÖ])(?<!\b[A-ZÅÄÖ]\.\s)|\.$|\)").search(text, b)
    hi = m.start() + (1 if m and m.group(0).startswith(".") else 0) if m else len(text)
    return lo, hi


def parse(seg):
    """author, title, volume, year, pages of a reference, as far as the patterns allow."""
    s = re.sub(r"^(?:se|jfr|jämför|om\s+\w+\s+se|se härom|härom|se även)\s+", "", seg.strip(" .,;"), flags=re.I)
    s = re.sub(r"^(?:[Dd]elvis\s+)?(?:av)?tryckt(?:a)?\s+(?:i|hos)\s+", "", s)
    author = title = volume = year = pages = ""
    if m := re.search(rf"(?<![\w.]){PAGES}", s):
        pages = m.group(0)
        s = (s[:m.start()] + s[m.end():]).strip(" ,.")
    if m := re.search(YEAR, s):
        year = m.group(1)
        s = (s[:m.start()] + s[m.end():]).strip(" ,.")
    s = re.sub(r"\s*\(?⟨arkiv⟩\)?", "", s)
    if m := SHORT.match(seg.strip()):
        author, s, volume = m.group(1), "", m.group(2) or ""
    elif m := re.match(rf"^(?:se\s+|jfr\s+)?({NAME})\s+([IVX]+)(?:\s\d)?,?\s+(\d{{1,4}}(?:\s?f+\.)?)\.?$", s):
        author, volume, pages, s = m.group(1), m.group(2), m.group(3), ""          # "Stiernman II 1806"
    elif m := re.match(rf"^({NAME})\s+(Bil(?:aga|\.)\s*\d+)\.?$", s):
        author, pages, s = m.group(1), m.group(2), ""                              # "Gödel Bilaga 3"
    elif m := re.search(WORK_OF, s):
        author = re.sub(r"(?<=[a-zåäö])s$", "", m.group(1))
        s = re.split(r",\s", norm(m.group(3)))[0] if m.group(3) else f"{m.group(1)} {m.group(2)}"
    elif m := re.search(r"\bi (?:ett annat|mitt) arbete,?\s+(.+)$", s):
        author, s = "Schück", m.group(1)
    elif m := re.search(rf"(?:^|\s)(?:av|hos)\s+({AUTHOR})(?::\s+|\s+\()(.*)$", s):   # "avtryckt av Gödel (Fornnorsk-…"
        author, s = m.group(1), m.group(2)
    elif m := re.search(rf"(?:^|\s)({AUTHOR}):\s+(.*)$", s):
        author, s = m.group(1), m.group(2)
    elif m := re.search(r"\butg(?:\.|iven|ivna|ivet) (?:av|af)\s+(.+)$", s):
        author, s = f"utg. {m.group(1).strip(' .,')}", s[:m.start()].strip(" ,.")
    if m := re.search(r"\s([IVXL]+)(?:[:.,]?\s?\d+)?$", s):
        volume = m.group(1)
        s = s[:m.start()].strip(" ,.")
    if not year and (m := re.search(r"\b(1[5-9]\d\d)\b", s)):
        year = m.group(1)
    title = s.strip(" ,.:")
    return author, title, volume, year, pages


def kind(seg, cues):
    s = seg.strip()
    work = {"author:title", "edited", "printed"} & cues
    if not INTERNAL_WORDS.sub("", s).strip():
        return "internal"                              # "se förut I sid. 250", "I sid. 224"
    if ARCHIVE.search(s) and not work:
        return "archive"
    if SHORT.match(s) or SHORT_BARE.match(s) or work or {"work-of", "own-work", "newspaper"} & cues \
            or {"journal", "pages"} <= cues or {"year", "pages"} <= cues:
        return "literature"
    if "journal" in cues and JOURNAL_ISSUE.search(s):
        return "literature"                            # "Fornvännen 1931", "Meddelanden XIV"
    if cues == {"pages"} and re.search(r"[A-ZÅÄÖ][a-zåäö]{2,}|\b[A-Z][a-z]+ [a-z]+", s):
        return "literature"                            # "De Orbibus sid. 4", "Fornnorsk-isländsk litteratur sid. 121"
    if cues <= {"year", "journal"}:
        return None                                    # a work discussed, a person's year, "Svenska akademien",
                                                       # "trycktes i akademiens Handlingar": not a citation
    return "unclear"


def candidates(vol):
    seen = {}
    for where, page, text, pages in units(vol):
        found = []
        for name, rx in CUES:
            for m in rx.finditer(text):
                a, b = m.span()
                if name == "pages" and re.match(r"s\.\s?\d", m.group(0)) and re.search(r"\bs\.\s?å\.", text[a:a + 6]):
                    continue
                if name == "author:title" and not CITE_START.search(text[max(0, a - 20):a]):
                    continue                           # "tillhört Rugman: Gautreks": not where a citation begins
                lo, hi = bounds(text, a, b)
                found.append((lo, hi, name))
        # one candidate per stretch: merge overlapping ones, collecting their cues
        found.sort()
        merged = []
        for lo, hi, name in found:
            if merged and lo < merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], hi)
                merged[-1][2].add(name)
            else:
                merged.append([lo, hi, {name}])
        # bare short references in parentheses ("Stiernman II 1806", "Gödel Bilaga 3"): no cue of their own
        for m in re.finditer(r"\(([^()]{4,60})\)", text):
            if SHORT_BARE.match(m.group(1).strip()) and not any(lo <= m.start(1) < hi for lo, hi, _ in merged):
                merged.append([m.start(1), m.end(1), {"short"}])
        # two works in one reference: "Klemming: … sid. 151 och Annerstedt: …"
        split = []
        for lo, hi, cues in sorted(merged):
            cut = [m.start(1) for m in re.finditer(rf"\s(?:och|samt|;)\s({AUTHOR}):\s+[A-ZÅÄÖ]", text[lo:hi])
                   if ":" in text[lo:lo + m.start()]]   # not "Otto von Friesen och Anders Grape: Om codex argenteus"
            starts = [lo] + [lo + c for c in cut]
            for a, b in zip(starts, starts[1:] + [hi]):
                part = text[a:b]
                part = re.sub(r"\s(?:och|samt)\s*$", "", part)
                split.append([a, a + len(part), cues if len(starts) == 1 else
                              {c for c in cues if c != "year" or re.search(YEAR, part)} | {"author:title"}])
        for lo, hi, cues in split:
            seg = norm(text[lo:hi]).strip(" ,;")
            if not seg or seg in ("»…«", "⟨arkiv⟩"):
                continue
            k = kind(seg, cues)
            if not k:
                continue
            pg = page
            for off, p in pages:
                if off <= lo:
                    pg = p
            key = f"{vol}|{pg}|{where}|{seg}"
            n = seen[key] = seen.get(key, 0) + 1
            ctx = norm(text[max(0, lo - 90):min(len(text), hi + 60)])
            author, title, volume, year, pg_ = parse(seg) if k != "internal" else ("", "", "", "", "")
            yield {"id": f"{key}|{n}", "vol": vol, "page": pg, "where": where, "kind": k,
                   "cue": " ".join(sorted(cues)), "author": author, "title": title, "volume": volume,
                   "year": year, "pages": pg_, "text": seg, "context": ctx}


# ---------------------------------------------------------------- the list of works

STOP = {"och", "i", "av", "af", "om", "över", "till", "för", "på", "the", "de", "der", "die", "des", "et", "la", "le",
        "f", "ff", "bil", "bilaga", "här", "nedan", "ovan", "förut", "se", "jfr", "härom", "etc", "sid", "s", "p",
        "uppl", "bd", "del", "nr", "n"}
# the author named in the sentence: "tryckta hos Annerstedt", "citerat efter B. Hildebrand", "Gödels katalog"
AUTHOR_IN_TEXT = re.compile(rf"\b(?:hos|av|efter|enligt)\s+((?:[A-ZÅÄÖ]\.\s?)*(?:{NAME}\s)?{NAME})(?![\w-])(?!\s*:)")
GENITIVE = re.compile(rf"^(?:se\s+|jfr\s+)?((?:[A-ZÅÄÖ]\.\s?)*{NAME})s\s+([a-zåäö][\wåäö.]*)\b")
LEAD = re.compile(r"^.*?\b(?:(?:av)?tryck(?:t|ta|es|ts)|omnämnes|citerat|utgivna?|beskrevs)\s+(?:hos|av|i|efter)\s+", re.I)


def surname(author):
    """'Severin Bergh' -> 'bergh', 'C. af Ugglas' -> 'ugglas', 'utg. Annerstedt' -> 'annerstedt',
    'Otto von Friesen och Anders Grape' -> 'friesen'."""
    a = re.split(r"\s(?:och|&)\s", re.sub(r"^utg\.\s*", "", author or ""))[0]
    words = re.findall(r"[A-ZÅÄÖÉ][\wåäöéüæø-]+", a)
    return words[-1].lower() if words else ""


def title_tokens(title):
    """A title's words for matching, abbreviations marked with a final '.': 'Fornnorsk-isl. litteratur' ->
    ['fornnorsk', 'isl.', 'litteratur']. Years, volume numbers, 'ff.' and the like are left out."""
    t = re.sub(r"\b1[5-9]\d\d(?:\s?[—–-]\s?\d{2,4})?\b|\b[IVXL]+\b|\bf+\.|\b\d+\b|[()»«,;:]", " ", title or "")
    out = []
    for w in re.findall(r"[\wåäöéüæø]+\.?", t.lower()):
        if w.rstrip(".") not in STOP:
            out.append(w)
    return out


def same_title(a, b):
    """Token by token, an abbreviation ('isl.') matching any word it begins ('isländsk')."""
    if len(a) != len(b) or not a:
        return False
    for x, y in zip(a, b):
        if x.rstrip(".") == y.rstrip("."):
            continue
        if x.endswith(".") and y.startswith(x[:-1]) or y.endswith(".") and x.startswith(y[:-1]):
            continue
        return False
    return True


def journal_of(text):
    """The journal a reference names, without its volume or year: 'Samlaren 1884 sid. 5 ff.' -> 'Samlaren'."""
    m = re.search(JOURNAL + r"(?:\s(?!1[5-9]\d\d|[IVXL]+\b|sid\.|s\.)[A-ZÅÄÖa-zåäö][\wåäö.-]*){0,6}", text)
    if not m:
        return ""
    j = norm(m.group(0)).rstrip(" .,")
    if j[0].islower() and (b := re.search(r"(?:\b[A-ZÅÄÖ][\wåäö-]*\s)(?:[a-zåäö][\wåäö-]*\s){0,2}$", text[:m.start()])):
        j = norm(b.group(0)) + " " + j                 # "Bohusläns fornminnesförenings tidskrift"
    return j


def work_of(r, works, last_by_author):
    """The key of the work a literature candidate cites, adding a new work where none matches."""
    author, title = r["author"], r["title"]
    journal = False
    if (j := journal_of(r["text"])) and (not title or len(title) > 60 or j.lower() in title.lower()):
        title, author, journal = j, "", True           # a journal: its articles' authors are not its own
    elif not author:
        if m := GENITIVE.match(r["text"]):             # "Gödels katalog", "Klemmings uppl. sid. 82"
            author, title = m.group(1), "" if re.match(r"uppl|upplaga|arbete|biografi", m.group(2)) else m.group(2)
        elif m := AUTHOR_IN_TEXT.search(r["text"]):    # "tryckta hos Annerstedt", "citerat efter B. Hildebrand"
            author = m.group(1)
            rest = r["text"][m.end():]
            title = norm(re.split(r"\s(?:sid|s|p)\.\s?\d", rest.lstrip(" :(").split(")")[0])[0]) if re.match(r"\s*[:(]", rest) else ""
    title = LEAD.sub("", title)
    if re.fullmatch(r"(?:[Dd]enna|[Dd]etta|[Dd]en|[Dd]et|[Dd]essa|[Hh]an|[Hh]ans)", title.strip(" .,")):
        title = ""                                     # "Denna, utgiven av B. E. Hildebrand"
    if not author and not journal and (m := re.fullmatch(rf"(?:se\s+|härom\s+|[Ss]e härom\s+)?((?:[A-ZÅÄÖ]\.\s?)*(?:{NAME}\s){{0,2}}{NAME})",
                                         title.strip(" .,"))):
        author, title = m.group(1), ""                 # "se Bengt Hildebrand": a name, not a title
    if len(title) > 90:                                # a whole clause: the part the cue stands in
        title = title[-90:].split(" ", 1)[-1]
    sn, tt = surname(author), title_tokens(title)
    if not tt and sn:                                  # "Gödel sid. 268": the work by Gödel cited last
        if sn in last_by_author:
            return last_by_author[sn]
        key = f"{sn}|"
    elif tt:
        key = next((k for k, w in works.items() if same_title(tt, w["tokens"])
                    and (not sn or not w["sn"] or sn == w["sn"])), None)
        if key is None:
            key = f"{sn}|{' '.join(t.rstrip('.') for t in tt)}"
    else:
        key = f"|{norm(r['text']).lower()}"
    w = works.setdefault(key, {"sn": sn, "tokens": tt, "authors": Counter(), "titles": Counter(), "forms": Counter(),
                               "vols": Counter(), "n": 0})
    if journal:
        w["journal"] = w.get("journal") or title
    if sn and not w["sn"]:
        w["sn"] = sn
    if tt and len([t for t in tt if not t.endswith(".")]) > len([t for t in w["tokens"] if not t.endswith(".")]):
        w["tokens"] = tt                               # the full form, for later abbreviations
    if w["sn"]:                                        # also a citation by title alone: "Fornnorsk-isländsk litteratur sid. 121"
        last_by_author[w["sn"]] = key
    return key


def label_of(cite):
    """A citation without its pages, volume and year: 'Gödel: Fornnorsk-isländsk litteratur (1897) sid. 20—33' ->
    'Gödel: Fornnorsk-isländsk litteratur'."""
    t = re.sub(rf"(?<![\w.]){PAGES}|\b(?:Bil(?:aga|\.)|bil\.|nr\.?|n:r|fig\.)\s?\d+\w?", " ", cite)
    t = re.sub(r"\(\s*\)|\bseqq\.", " ", t)
    for _ in range(3):
        t = re.sub(r"(?:,?\s+|^)(?:[IVXL]+|\(?1[5-9]\d\d(?:\s?[—–-]\s?\d{2,4})?\)?|\d{1,4}(?:\s?f+\.)?|och|samt|f+\.)\s*[,.]?\s*$", "", t)
    return norm(t).strip(" ,.:;")


def is_cited(r):
    """A candidate that is a citation of a printed work: as classified, or as the editor decides."""
    v = r.get("verdict", "").strip().lower()
    return v == "ja" or r["kind"] == "literature" and v != "nej"


def xml_id(key, taken):
    """A work's id in the TEI: 'gödel|fornnorsk isländsk litteratur' -> 'lit-gödel-fornnorsk-isländsk-litteratur'."""
    words = re.findall(r"[\wåäöéüæø]+", key.lower().replace("_", " "))
    base = "lit-" + "-".join(words)[:48].rstrip("-") if words else "lit-x"
    base = re.sub(r"^lit-(\d)", r"lit-_\1", base)
    i, out = 1, base
    while out in taken:
        i += 1
        out = f"{base}-{i}"
    taken.add(out)
    return out


def build_works(vols):
    """literature.tsv from the candidate files of the given volumes; each file's auto_work column is filled in."""
    works, files = {}, {}
    last = {}                                          # author -> the work cited last, across the volumes in order
    for v in vols:
        path = OUT / f"literature-{v}.tsv"
        if not path.exists():
            continue
        with path.open() as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
        files[v] = (path, rows)
        for r in rows:
            r["auto_work"] = ""
            if not is_cited(r):
                continue
            key = r["auto_work"] = work_of(r, works, last)
            key = r.get("work", "").strip() or key     # the editor's choice
            w = works.setdefault(key, {"sn": "", "tokens": [], "authors": Counter(), "titles": Counter(),
                                       "forms": Counter(), "vols": Counter(), "n": 0})
            w["authors"][r["author"]] += 1 if r["author"] else 0
            w["titles"][r["title"]] += 1 if r["title"] and len(r["title"]) <= 90 else 0
            w["forms"][r["text"]] += 1
            w.setdefault("labels", Counter())[label_of(cite_text(r["text"]))] += 1
            w["vols"][v] += 1
            w["n"] += 1
    for path, rows in files.values():
        with path.open("w", newline="") as fh:
            wr = csv.DictWriter(fh, COLUMNS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            wr.writeheader()
            wr.writerows(rows)
    old = {}
    if WORKS.exists():
        with WORKS.open() as fh:
            old = {r["id"]: r for r in csv.DictReader(fh, delimiter="\t")}
    out = {}
    for key, w in works.items():
        if not w["n"]:
            continue
        prev = old.get(key, {})
        labels = [x for x in w.get("labels", Counter()).most_common() if x[0]]
        best = max(labels, key=lambda x: (":" in x[0], x[1], len(x[0])))[0] if labels else ""
        row = {"id": key, "xml_id": prev.get("xml_id", ""), "label": w.get("journal") or best,
               "author": (w["authors"] + Counter()).most_common(1)[0][0] if +w["authors"] else "",
               "title": (w["titles"] + Counter()).most_common(1)[0][0] if +w["titles"] else "",
               "forms": " | ".join(f"{f} ({n})" for f, n in w["forms"].most_common()),
               "citations": str(w["n"]),
               "volumes": " · ".join(f"{VOLUMES[v]['part']} {n}" for v, n in w["vols"].items())}
        for c in WORK_COLUMNS:
            if c not in WORK_AUTO:
                row[c] = prev.get(c, "")
        out[key] = row
    for key, prev in old.items():                      # no citation left: kept if the editor wrote in it
        if key not in out and any(prev.get(c) for c in WORK_COLUMNS if c not in WORK_AUTO):
            out[key] = {**prev, "citations": "0", "volumes": ""}
    taken = set()                                      # a row keeps its id; a new row, or one that lost it, gets one
    for r in out.values():
        if r["xml_id"] in taken:
            r["xml_id"] = ""
        taken.add(r["xml_id"])
    for key, r in sorted(out.items()):
        if not r["xml_id"]:
            r["xml_id"] = xml_id(key, taken)
    nat = lambda r: (r["id"].split("|")[0] or "~", r["id"])
    with WORKS.open("w", newline="") as fh:
        wr = csv.DictWriter(fh, WORK_COLUMNS, delimiter="\t", lineterminator="\n")
        wr.writeheader()
        wr.writerows(sorted(out.values(), key=nat))
    n = sum(int(r["citations"]) for r in out.values())
    print(f"{len(out)} works, {n} citations ({len(set(out) - set(old))} new, {len(set(old) - set(out))} gone) -> {WORKS}")
    write_list(out)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def write_list(works):
    """tei/literature.xml: one <bibl xml:id> per work (a row with same_as is counted under its target)."""
    items = []
    for r in sorted(works.values(), key=lambda r: r["xml_id"]):
        if r.get("same_as", "").strip() in works:
            continue
        parts = []
        if r.get("author_full") or r.get("title_full"):
            if r.get("author_full"):
                parts.append(f"<author>{esc(r['author_full'])}</author>")
            if r.get("title_full"):
                parts.append(f"<title>{esc(r['title_full'])}</title>")
        else:                                          # not identified: the work as Schück cites it
            parts.append(esc(r.get("label") or r.get("title") or r.get("author") or r["id"]))
        if r.get("place"):
            parts.append(f"<pubPlace>{esc(r['place'])}</pubPlace>")
        if r.get("year"):
            parts.append(f"<date>{esc(r['year'])}</date>")
        if r.get("libris"):
            parts.append(f'<idno type="{"libris" if "libris" in r["libris"] else "url"}">{esc(r["libris"])}</idno>')
        if r.get("note"):
            parts.append(f"<note>{esc(r['note'])}</note>")
        cert = "" if r.get("author_full") or r.get("title_full") else ' cert="low"'
        items.append(f'<bibl xml:id="{r["xml_id"]}"{cert}>{"".join(parts)}</bibl>')
    LIST_TEI.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="sv">\n'
        '<teiHeader><fileDesc><titleStmt><title>Schück digital: tryckta verk som Schück hänvisar till</title></titleStmt>\n'
        '<publicationStmt><authority>Schück digital (generated by scripts/literature.py from data/sources/literature.tsv;'
        ' the works are found and grouped automatically, an entry with cert="low" is not yet identified by an editor)'
        '</authority></publicationStmt>\n'
        '<sourceDesc><p>The works cited as sources in the edition\'s text: the author and title as Schück cites them, or as an'
        ' editor has identified them.</p></sourceDesc></fileDesc></teiHeader>\n'
        '<text><body><listBibl>\n' + "\n".join(items) + '\n</listBibl></body></text>\n</TEI>\n')
    print(f"{len(items)} works -> {LIST_TEI}")


# ---------------------------------------------------------------- the citations in the TEI

# where the citation begins and ends in a candidate's text (a clause, or a parenthesis)
VERBS = (r"(?:av|på nytt )?tryck(?:t|ta|es|ts|tes)|avtryck(?:t|ts)|utgiven|utgivet|utgivits|utgåvos|utgavs|utgivna(?=\s+av\b)|publicerat|återfinnas|finnes|finnas|"
         r"visat|meddelats|kommer fram|avbildad|avbildas|avbildat|omtalas|omnämnes|citerar|citerat|läses|intogs|"
         r"upptagit|redogjort|återgivits|uttalat|beskrevs|framgår|anfört|anför|anlitats")
VERB_LEAD = re.compile(rf"^.*\b(?:{VERBS})\b(?:\s+(?!(?:i|hos|av|efter|från)\b)[\wåäö:]+){{0,3}}?"
                       r"\s+(?:i|hos|av|efter|från|här)\s+(?:(?:arbetet|uppsatsen|boken|avhandlingen|skriften)\s+)?(?=[A-ZÅÄÖ»])")
SE_LEAD = re.compile(r"^.*?\b(?:[Ss]e|[Jj]fr)\b:?\s+(?:(?:vidare|utförligt|ock|även|härom|här|förut)\s+)*(?=[A-ZÅÄÖ»])")
# "Se utförligt om detta i Meddelanden …", "Om hans samling se en uppsats i Fornvännen 1931"
SE_LEAD2 = re.compile(r"^.*?\b(?:[Ss]e|[Jj]fr|[Jj]ämför)\b:?\s+(?:[\wåäö]+\s+){0,4}?(?:i|hos|av)\s+(?=[A-ZÅÄÖ»])")
CITE_LEAD = re.compile(r"^(?:(?:[Ss]e|[Jj]fr|[Jj]ämför|[Hh]ärom|[Ee]nligt|[Hh]os|i|av|vidare|utförligt|ock|även)\s+|I\s+(?=[A-ZÅÄÖ»]))+")
# a comma before a lowercase word ends it, unless its volume, pages or year follow: "Dals biografi, som är sakrik"
CITE_END = [re.compile(r",\s(?!sid\.|s\.|p\.|pag\.|nr\b|n:r|bil|utg|udg|uppl|fig|f+\.|\(|\d|[IVXL]+\b|[A-ZÅÄÖ]|i\s[A-ZÅÄÖ]"
                       r"|[^,;]{0,14}\d)\S.*$"),
            re.compile(r"\s—\s.*$"),
            re.compile(r"(?<=[\d)])\s+(?:har|hade|är|var|kom)\b.*$"),
            re.compile(r"\s+(?:har jag|vilken|som)\b.*$")]


def cite_text(text):
    """The citation in a candidate's text: from the author or the work to its volume, year or pages, without the
    words around it ("Brevet är avtryckt av Gödel i …", "… sid. 44: »…«") or an archival citation in it;
    "" where nothing is left."""
    t = text.split("»…«")[0]
    t = re.split(r"\s*\(?(?:i\s)?⟨arkiv⟩", t)[0]
    if t.count("(") > t.count(")"):                 # the candidate ends inside a parenthesis: its part with the pages
        i = t.rindex("(")
        after = t[i + 1:]
        t = after if re.search(r"[A-ZÅÄÖ]", after) and re.search(r"\d|\b[IVXL]+\b", after) else t[:i]
    t = re.sub(r"^[^»]+»\s+", "", t)                # the end of a quotation before it: "Hadorphius.» Schlyters upplaga"
    m = next((m for m in CUES[0][1].finditer(t) if CITE_START.search(t[max(0, m.start() - 20):m.start()])), None)
    if m:                                           # "… av Resenius: Lexicon islandicum"
        t = t[m.start():]
    elif m := re.search(WORK_OF, t):                # "uppgifterna i Dals biografi", not "… reste han från Skåne"
        rest = t[m.end(2):]
        t = t[m.start(1):m.end(2)] if re.match(r"\s+[a-zåäö]", rest) and not re.match(
            rf"\s+(?:i|av)\s+[A-ZÅÄÖ]|\s*,?\s*{PAGES}", rest) else t[m.start(1):]
    elif m := SE_LEAD.match(t) or SE_LEAD2.match(t):    # "Om Verelius' … se Fornvännen 1931"
        t = t[m.end():]
    elif m := VERB_LEAD.match(t):                   # "Brevet är avtryckt av Gödel i …"
        t = t[m.end():]
    t = CITE_LEAD.sub("", t)
    for rx in CITE_END:
        t = rx.sub("", t)
    t = re.sub(r"\s(?:och|samt)\s*$", "", t.rstrip(" ,;:([]"))
    t = re.sub(r"(?<=\d)\.$|(?<=[a-zåäö]{5})\.$|(?<=[)\]])\.$", "", t).rstrip(" ,;:([]")
    if t.count("(") > t.count(")"):
        t = t[:t.rindex("(")].rstrip(" ,")
    if re.match(PAGES, t) or len(t) > 160:
        return ""                                   # "sid. 333: »Denna …»", a whole sentence
    if not re.search(r"(?<!^)[A-ZÅÄÖ]", t) and (re.search(PAGES, t) and re.search(
            r"\b(?:förut|här|ovan|nedan|[Jj]ämför|[Ss]e|[Jj]fr)\b", t) or len(t.split()) >= 4 and not re.search(r"[\d:]", t)):
        return ""                                   # within the work ("Jämför sid. 398"), or a sentence, not a work
    return t if re.search(r"[A-ZÅÄÖ]", t) and len(t) >= 4 else ""


_marked = {}


def marked(vol):
    """[(text, cite, xml_id)] of the citations of printed works in a volume, for scripts/to_tei.py: the candidate's
    text as it stands in the TEI (quotations as "»…«", archival citations as "⟨arkiv⟩"), the citation in it
    (cite_text) and the work it cites; longest first."""
    if vol in _marked:
        return _marked[vol]
    path = OUT / f"literature-{vol}.tsv"
    if not path.exists() or not WORKS.exists():
        return []
    with WORKS.open() as fh:
        works = {r["id"]: r for r in csv.DictReader(fh, delimiter="\t")}

    def target(k, seen=()):
        to = (works.get(k) or {}).get("same_as", "").strip()
        return target(to, seen + (k,)) if to and to in works and to not in seen else k
    out = {}
    with path.open() as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            k = target(r.get("work", "").strip() or r["auto_work"])
            t = cite_text(r["text"])
            if is_cited(r) and k in works and works[k].get("xml_id") and t and t in r["text"]:
                out.setdefault(r["text"], (t, works[k]["xml_id"]))
    _marked[vol] = sorted(((text, t, x) for text, (t, x) in out.items()), key=lambda x: -len(x[0]))
    return _marked[vol]


def write_candidates(vol):
    out = OUT / f"literature-{vol}.tsv"
    old = {}
    if out.exists():
        with out.open() as fh:
            old = {r["id"]: r for r in csv.DictReader(fh, delimiter="\t")}
    rows = list(candidates(vol))
    for r in rows:
        r["auto_work"] = ""
        for c in REVIEW:
            r[c] = (old.get(r["id"]) or {}).get(c, "")
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    count = {k: sum(1 for r in rows if r["kind"] == k) for k in ("literature", "internal", "archive", "unclear")}
    print(f"{vol}: {len(rows)} candidates ({', '.join(f'{v} {k}' for k, v in count.items())}) -> {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vol")
    a = ap.parse_args()
    vols = [v for v in VOLUMES if (ROOT / "tei" / f"schuck-{v}.xml").exists()]
    for v in ([a.vol] if a.vol else vols):
        write_candidates(v)
    build_works(vols)


if __name__ == "__main__":
    main()
