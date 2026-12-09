# Sources: Schück's citations of manuscripts and archive volumes

| file | written by | what |
|---|---|---|
| `manuscripta.tsv` | `scripts/manuscripta.py` | KB, UUB and RAA records on manuscripta.se: shelf key, record, IIIF manifest, date, title |
| `riksarkivet.tsv` | `scripts/riksarkivet.py` | the Riksarkivet volumes Schück cites (Kanslikollegium, De la Gardie collection) |
| `citations.tsv` | `scripts/sources.py` | inventory of every citation in the TEI, and whether `to_tei.py` tags it |
| `corrections.tsv` | by hand | misprinted shelfmarks, linked in their corrected form (TEI `choice/sic/corr`, `resp="#editor"`); a row whose printed text opens with a holder (`K. B. Gahm sign. U 112`) corrects that citation's holder |
| `manual.tsv` | by hand | citations the rules in `to_tei.py` miss or get wrong |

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
