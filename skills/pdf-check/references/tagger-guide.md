# Tagging a whole untagged PDF

Read this before tagging an untagged PDF from scratch (Pattern 6 in
`remediation-patterns.md`). It is for the optional advanced tier, and it describes a project,
not a quick fix. Be sure first that the source document is gone and that the content cannot
become a web page.

The method was carried through on a 96-page untagged QuarkXPress handbook: 2,605 MCIDs, 37
page-design signatures, the verifier passing on every page. That result is the upstream
author's and was not reproduced for this port.

## Contents

- [The engine and the config](#the-engine-and-the-config)
- [Order of work](#order-of-work)
- [How the engine is built](#how-the-engine-is-built)
- [Decisions that come up for each design](#decisions-that-come-up-for-each-design)
- [Table regularity and headers](#table-regularity-and-headers)
- [The checks, after every round](#the-checks-after-every-round)
- [What it costs](#what-it-costs)

## The engine and the config

`scripts/advanced/tagger_engine.py` knows nothing about any one document. It holds the
content parser, the page plan (what to mark and what elements to build), three handlers
(`sheet`, `worksheet`, `toc`), the factory for structure elements, and `build()`. It is not
rebuilt for each document.

`scripts/advanced/example_tagger_config.py` is a complete working config for that handbook.
Read it to see what a real `PAGE_CLASSES` and `CONFIGS` pair looks like: anchors, bands,
builder functions, and a parser that turns the printed contents into bookmarks. A new
document is a new config file like it, calling:

```python
build(src, dst, PAGE_CLASSES, CONFIGS, doc_title=..., doc_lang=..., bookmarks_fn=...)
```

The coordinates in the example belong to that one document and will not transfer. The shape
of the file does.

## Order of work

Do not start by tagging page 1.

1. Take a census. Script a pass over the whole document that records, for each page, the set
   of font and size signatures, the rotation, and the painting operators. Group the pages
   into design classes. This is the list of materials: it says how many handlers (structural
   strategies) and how many configs (settings for one design) are needed, and which pages are
   siblings. Expect the census to undercount. Pages that look alike can differ in meaning,
   and an estimate of four to six designs became eleven on inspection.
2. Tag one family at a time, largest and simplest first. After every round run the full
   verifier over the whole document. Pages not yet touched stay pixel-identical too.
3. Finish with the front matter, the contents list and the odd pages left over, then the
   document's metadata and bookmarks.

## How the engine is built

These choices held up across every page design in the handbook. Keep them.

- Always rebuild from the untouched original, never from a file that is already tagged. It
  follows that every document-level fix (title, language, viewer preferences, bookmarks) is
  made inside the build. A fix made anywhere else is lost on the next rebuild.
- One shared content parser (`parse_page`) produces text objects made of lines. Each line has
  its first and last operator index, its fonts, its effective size, and its runs with absolute
  positions along the writing direction. The coordinate model covers rotation: each text
  object has a `rot` ("H" or "R90", from the Tm matrix), each line a `row` (its position
  across the writing direction, which stacks the lines for reading) and a `wx` (its absolute
  position along it, which anchors table columns across text objects that start at different
  x). The parser asserts on operators it does not handle. Extend it for each producing
  program.
- A registry of handlers. A handler is one structural strategy: `sheet` for linear text,
  `worksheet` for banded tables, `toc` for a contents list. A new page design is normally a
  new config for an existing handler. A new handler is rare (one for about every 40 pages in
  the handbook). If you find yourself rewriting a handler for one page, what you probably
  want is a config key whose default keeps the existing behavior (`h1_stack_max`, `footer_y`,
  `min_cell_gap`).
- The page plan as the go-between. A handler produces a plan: marks, which are ranges of
  operators to wrap in BDC and EMC, and items, which are a tree of nodes with a type, kids
  and attributes. Handlers never touch pikepdf objects. One emitter turns plans into rebuilt
  page content and structure elements. This keeps handlers small and the tree code written
  once.
- The element factory takes Alt, ActualText and Scope, so any handler can attach meaning.
  Figures get a prose description. Glyphs from a symbol font get their own Span with real
  Unicode ActualText (a ballot X is U+2717; without it `(cid:N)` is read as silence). Header
  cells get Scope.
- One Document root, with StructParents on each page and a ParentTree. An element that
  crosses pages needs MCR dictionaries with an explicit `/Pg`, which is usually not worth it.
  A contents list that runs over two pages is written as two sibling TOC elements. The harm
  is low, and it goes in the list of what was left.

## Decisions that come up for each design

- Flow diagrams and pages of boxes and arrows. Linear tagging interleaves cells that share a
  baseline in the middle of a sentence. Tag an H1 and one Figure over the groups of body text,
  with a full prose description of the flow. The arrows stay artifacts.
- Real two-column tables inside pages of prose. When cells share baselines, reuse the table
  handler in horizontal orientation instead of adding splitting logic to the linear handler.
- A right-aligned contents list. The entry number is a Lbl, the title and page runs are one P
  in each TOCI, and a wrapped title joins the open entry. Watch `footer_y`: a default footer
  band can mark the last real entry on the page as an artifact. The coverage check passes
  content that is marked as an artifact and should not be. Only a person reading the dump
  catches it.
- Bookmarks from the printed contents. The bytes in the page content are useless under a
  custom encoding, so decode the text with a parser that reads ToUnicode maps (PyMuPDF or
  pdfplumber), check how printed page numbers map to PDF pages against real footers, and
  guard the parser with assertions (entry numbers in sequence, no entry without a target).
  Writing the outline paints nothing, so the visual check is unaffected.

## Table regularity and headers

Acrobat's Full Check applies two table rules that `verify_tags.py` cannot see, and an outside
reviewer who runs it will find them. On the handbook, 24 of 43 tables failed at first.
Regularity: every row adds up to the same number of columns, counting ColSpan. Headers: a
first row that is all TH, or a first column that is. Tagging only the cells where text landed
fails Regularity on every sparse row: blank practice boxes, empty yes, no and partial columns,
a header row with no corner cell.

The fix is made when the elements are written, not when the page is parsed. Cells are already
keyed by the index of their column anchor, so every grid position is known.

- Walk the full grid for each TR (the table's width is `len(anchors)`), including the empty
  cells. Real cells are marked in the same order, so MCID numbering does not change.
- A group label's TH gets ColSpan over the empty run up to the next occupied column. A
  section label in a three-column table spans 3. A label followed by a comments cell spans up
  to that cell, and the cell is a TD.
- Every other empty position gets an empty structure cell: a TD in a data row, a TH with
  Column scope in a header row (the unlabeled corner over a column of row labels, or an
  unlabeled symbol column). Empty cells carry no MCIDs, so none of the three verifier checks
  is affected.
- A table with no visible header row: choose the column that labels each row (the condition
  column of a table of rules) and make it TH with Row scope through the config. Do not invent
  a header row that is not on the page.

Check this apart from the tagger. `table_audit.py` walks the structure tree, works out each
row's effective width (the sum of its ColSpans) and applies Acrobat's header test. Run it
before and after. An Acrobat Full Check by someone outside the work is a cheap independent
review. On a clean build the only items it leaves are the two it always leaves to a person:
logical reading order and color contrast.

## The checks, after every round

`verify_tags.py original modified`, over the whole document:

1. Pixel identity on all pages at a fixed resolution.
2. Read-back of every MCID by a second parser, with no duplicates, no unclaimed MCIDs and no
   empty elements.
3. Text coverage: every painted character on every tagged page is inside an MCID or an
   explicit Artifact, with artifact counts for each page. A sudden jump in one page's count
   is how dropped content shows up.

Then `pdf_a11y_check.py` for the tag counts, headings, alternative text and scope, and the
before and after table.

None of this lets anyone say the result "is accessible" or conforms to PDF/UA. A person with
a screen reader is the acceptance test.

## What it costs

The parser, the plan and emitter, and the verifier work for any document as they are.
Handlers carry over between documents of the same broad kind. What is set for each design is
the classifier config (fonts, sizes, bands, anchors) and the decisions above. The first
document from a template family takes several working sessions. Its siblings inherit the
handlers and most configs and are mostly machine time and review of the alternative text.
