# Changelog

The releases of Schück digital. Versions are semantic: MAJOR for a change in how the TEI is structured or what
its markup means, MINOR for new text, markup, register entries or reader features, PATCH for corrections. Each
release is tagged `vX.Y.Z`; its TEI, EPUBs and source tables are attached to the
[GitHub release](https://github.com/PatrikGranholm/Schuck-digital/releases). How to make one: `scripts/release.py`.

## [Unreleased]

## [1.0.0] – 2026-12-17

The first release: all eight volumes of Henrik Schück, *Kgl. Vitterhets historie och antikvitets akademien. Dess
förhistoria och historia* (Stockholm 1932–1944), as TEI, EPUB and an online reader with the facsimile.

### Text

- 4,053 pages in TEI P5, one file per volume. The text is OCR (dots.mocr; the PDF's text layer where it failed)
  and is not proofread: 9 pages of vol. I are checked against the page images, and some pages that the OCR
  could not read were transcribed with AI assistance (marked in the TEI and the reader).
- Chapters, parts, plates and page numbering follow each volume's table of contents. Footnotes and sidenotes
  stand at their anchors; sidenotes the OCR dropped are taken from the printed table of contents.
- The printed errata (Rättelser) are applied. In quotations, the old spelling is restored where the OCR had
  modernised it.

### Markup

- Quotations.
- Source citations (K. B., R. A., U. B. …) with their shelfmarks. Shelfmarks are linked to manuscripta.se and
  Riksarkivet where the record is found, with the IIIF manifest where digitised. Misprinted shelfmarks are
  corrected as choice/sic/corr. `data/sources/concordance.tsv` gives Schück's shelfmarks beside today's.
- Persons and places (named-entity recognition), linked to a register (`tei/register.xml`, 6,732 persons and
  2,236 places), with Wikidata and other identifiers where identified. Most identifications are automatic.
- References within the work (`se förut sid. 40`, `I sid. 224`): 212 links to the page, 120 of them to
  another volume.
- Citations of printed works: 339 citations of 226 works (`tei/literature.xml`). The works are found and grouped
  automatically and are not yet identified (`data/sources/literature.tsv`).

### Reader

- https://patrikgranholm.github.io/Schuck-digital/: the text beside the facsimile, which follows the scroll.
  Footnotes are popovers, sidenotes stand in the margin, and the printed table of contents can be shown beside
  the text.
- Views:
  - Citat: the quotations.
  - Källor: the source citations by repository and shelfmark, or as a concordance with a filter by
    institution and a TSV download.
  - Litteratur: the printed works cited.
  - Personer and Orter: the register.
  - Sök: full-text search, optionally folding historical spelling.
- Cited manuscripts that are digitised open in Mirador beside Schück's page.
- Go to a page by its number or image, open a page in the facsimile, and set the text size and column width.

### EPUB

- One EPUB 3 per volume, with footnotes, sidenotes as subheadings, plates and the printed page numbers.
