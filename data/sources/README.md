# Sources: Schück's citations of manuscripts and archive volumes

| file | written by | what |
|---|---|---|
| `manuscripta.tsv` | `scripts/manuscripta.py` | KB, UUB and RAA records on manuscripta.se: shelf key, record, IIIF manifest, date, title (RAA: the academy's minutes and royal letters by volume, other records by whole shelfmark) |
| `riksarkivet.tsv` | `scripts/riksarkivet.py` | the Riksarkivet volumes Schück cites (Kanslikollegium, De la Gardie collection) |
| `citations.tsv` | `scripts/sources.py` | inventory of every citation in the TEI, and whether `to_tei.py` tags it |
| `corrections.tsv` | by hand | misprinted shelfmarks, linked in their corrected form (TEI `choice/sic/corr`, `resp="#editor"`); a row whose printed text opens with a holder (`K. B. Gahm sign. U 112`) corrects that citation's holder |
| `manual.tsv` | by hand | citations the rules in `to_tei.py` miss or get wrong |
| `concordance.tsv` | `scripts/concordance.py`, then by hand | one row per shelfmark: Schück's references beside today's holder, shelfmark and record; the reader's Källor (list and concordance) is built from it |
| `literature-<vol>.tsv` | `scripts/literature.py`, then by hand | candidates for the printed works Schück cites as sources, per volume: literature, references within the work, untagged archival citations |
| `literature.tsv` | `scripts/literature.py`, then by hand | one row per printed work cited, from the literature candidates of all volumes; `tei/literature.xml` and the citations' `<bibl type="literature">` in the TEI are made from it |

## manual.tsv

One row per edge case, tab-separated; lines starting with `#` are comments. `to_tei.py` applies every row
after its own rules and reports a row whose text it does not find in the volume.

| column | meaning |
|---|---|
| `vol` | volume id: `1932`, `1933a`, `1933b`, `1935`, `1936`, `1943a`, `1943b`, `1944` |
| `text` | the citation exactly as it stands in the TEI text (spelling, spaces and dashes as printed). Every occurrence in the volume becomes one `<bibl type="source">`; whatever the rules tagged across it is dropped. Make it long enough to match only where you mean it |
| `holder` | `KB`, `UUB` or `RAA`: where the shelfmarks are looked up in `manuscripta.tsv`. Empty when there is no lookup |
| `shelfmarks` | parts of `text` to tag as `<idno type="shelfmark">`, separated by `\|`. They are found in order, each after the one before it. Each is looked up under its normalised key (`sign. M 11, 4` → `M 11:4`), and linked when manuscripta.se has it digitised. Add `=KEY` to look up another key (`F c. 1=FC 1`; a bare number such as the `4` of `F c. 1, 2, 3, 4` has no key of its own and needs one: `4=FC 4`), or `=URL` to link a record directly (manuscripta.se or Riksarkivet; the IIIF manifest is added when the tables know it) |
| `action` | `tag` (default) or `skip`: `skip` only removes what the rules tagged across `text`, for a false citation |
| `note` | page and reason, for the next reader |

A holder at the start of `text` (`K. B.`, `U. B.`, `R. A.` …) is tagged as `<orgName>`. After editing, rebuild the
volume (`scripts/to_tei.py --vol <vol> --validate`) and the site.

## concordance.tsv

One row per shelfmark Schück cites, per repository as he names it (K. B., R. A., U. B. …), tab-separated.
`scripts/concordance.py` writes it from the TEI of all volumes; edit it in a spreadsheet or text editor and keep it
tab-separated. A rerun rewrites only the columns marked *auto*, adds rows for new shelfmarks, and keeps every row an
editor has written in, also when no citation is left for it. `scripts/build_site.py` reads the file (refreshed from
the TEI as a rerun would) for the reader's Källor.

| column | meaning |
|---|---|
| `id` | *auto*. Repository code and the record URL or normalised shelfmark (`KB\|fc 2`). Do not edit: it is how a rerun finds the row |
| `repository` | *auto*. The repository as Schück names it; `Övriga` when he names none |
| `shelfmark` | *auto*. The shelfmark, normalised (`F c. 2` → `Fc 2`); a manuscripta.se record's own shelfmark; a Riksarkivet volume without a printed shelfmark: its volume number (`E 1626`) |
| `printed` | *auto*. Schück's references with their count, most frequent first, separated by ` \| `; a misprint (`corrections.tsv`) is marked `[sic]` |
| `citations`, `volumes` | *auto*. Number of citations, and per volume (`II 12 · III 7`) |
| `holder` | today's holder |
| `modern_shelfmark` | today's shelfmark or reference code |
| `url` | the record: manuscripta.se, Riksarkivet, a library catalogue. Shown as a link in Källor. On a row the rules left unlinked, `scripts/to_tei.py` also links the shelfmark in the text to it (`idno/@corresp`), with the IIIF manifest (`@facs`) when `manuscripta.tsv` or `riksarkivet.tsv` has the record digitised |
| `title` | the record's title |
| `same_as` | the `id` of another row: this row's citations are listed under that one (spelling variants the rules keep apart, such as `Mindre sekreta deputationens acta` / `acter`) |
| `note` | anything for the next reader; shown in the concordance |

`holder`, `modern_shelfmark`, `url` and `title` are filled from `manuscripta.tsv` and `riksarkivet.tsv` when the row
is linked and the cell is empty. A value written by hand is never overwritten; empty a cell to have it refilled.
How citations are grouped (normalisation, `vol.` with its collection, a bare number continuing the shelfmark before
it, the repository named last before a shelfmark) is described at the top of `scripts/concordance.py`.

After editing: `scripts/build_site.py` (and a rerun of `scripts/concordance.py` after the TEI changes). After adding
or changing a `url`: first `scripts/to_tei.py --vol <vol>` for each volume in the row's `volumes`, so the text links
it too. A row linked this way keeps its `id` and Schück's shelfmark. A manuscripta.se record must be in
`manuscripta.tsv` for its manifest to be found (all KB, UUB and RAA records are; `scripts/manuscripta.py` refreshes it).

## literature.tsv and the candidate files (literature-<vol>.tsv)

The printed works Schück cites as his sources (not the works he discusses as part of the history).
`scripts/literature.py` finds the candidates in the TEI by their cues (`Author: Title`, a year in brackets with a
page, `sid. 12`, `utg. av`, `tryckt i`, a journal with its volume or year) and writes one file per volume; how the
cues and classes work is described at the top of the script.

Each citation (a `literature` candidate the editor has not rejected, or one with verdict `ja`) is marked up by
`scripts/to_tei.py` as `<bibl type="literature" corresp="literature.xml#<xml_id>">` around the citation itself:
the candidate's text without the words around it (`Brevet är avtryckt av Gödel i Fornnorsk-isländsk litteratur,
sid. 123` → `Gödel i Fornnorsk-isländsk litteratur, sid. 123`; `cite_text()` in the script). The candidate is
found in the TEI by its whole text, so a bare `Gödel` is marked only where it was found. `tei/literature.xml`
lists the works; the reader shows them under Litteratur.

In a candidate file the editor fills in `verdict` (`nej`: not a citation of a printed work; `ja`: a citation,
also where the candidate is classified otherwise), `work` (the `id` of the
right row in `literature.tsv`, where `auto_work` is wrong) and `note`. A rerun keeps them for candidates whose text
and place are unchanged.

`literature.tsv` has one row per work: `id`, `label` (the work as the reader names it until it is identified:
its fullest citation without pages, volume or year, or the journal's name), `author`, `title`, `forms` (Schück's
references with their count), `citations` and `volumes` are rewritten by every run; `xml_id` (the work's id in
the TEI) is given once and kept; `author_full`, `title_full`, `year`, `place`, `libris`,
`same_as` (the `id` of another row, for variants the rules keep apart) and `note` are the editor's and kept, also
when no citation is left for the row. A candidate with only an author (`Gödel sid. 268`) is counted under the work
by that author cited last before it; a journal (`Samlaren 1884 sid. 5`) under the journal.

In `tei/literature.xml` a work the editor has not identified (no `author_full` or `title_full`) is its label,
with `cert="low"`; an identified one has `<author>`, `<title>`, `<pubPlace>`, `<date>` and `<idno>` (from `libris`).

After editing: `scripts/literature.py` (all volumes), then `scripts/to_tei.py --vol <vol>` for the volumes whose
citations changed (not needed when only the columns of `literature.tsv` changed), then `scripts/build_site.py`.
