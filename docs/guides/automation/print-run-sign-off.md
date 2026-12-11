# A print run with proofs and sign-off

[Documentation home](../../README.md) · [Guides](../README.md) · [Data merge and imposition](../output/imposition.md) · [Color and print](../finishing/color-and-print.md)

The job: business cards for the whole team, on press sheets, and nobody sends a file to the printer until a named
person has said yes to exactly that file. Print is the unforgiving one, so the order is fixed: validate the data,
impose, proof, sign off, package. Change anything afterwards and the next check says what moved.

Ten commands, a few seconds of machine time, and one human looking at a proof page.

| You bring | Vixl writes |
| --- | --- |
| `card.json`: the card as a recipe | `card.vixl`, the template at trim size with bleed |
| `staff.csv`: one row per card | `cards-print.pdf`: imposed sheets with crop and registration marks, vector text |
| `press.icc`: your printer's profile | `cards-softproof.png`, and `cards-sheet.vixl`, the editable sheets |
| A reviewer | `review/cards-proof.html`, their decisions JSON, `card.vixl.approval/` and `cards-run-1.zip` |

## 1. The template and the data

<!-- docs-test: save card.json -->
```json
[
  {"type": "variable", "name": "name", "value": "Alexandra Whitfield-Okafor"},
  {"type": "variable", "name": "role", "value": "Head of Wholesale Partnerships"},
  {"type": "variable", "name": "email", "value": "alexandra.whitfield@harbourroast.example"},
  {"type": "variable", "name": "phone", "value": "+1 555 0100"},
  {"type": "layout-apply", "name": "business-card", "seed": 5, "palette": "cream-marigold",
   "title": "${name}", "subtitle": "${role}", "body": "${email}\n${phone}"}
]
```

<!-- docs-test: save staff.csv -->
```csv
name,role,email,phone
Ada Moreno,Head Roaster,ada@harbourroast.example,+1 555 0101
Sam Okafor,Wholesale,sam@harbourroast.example,+1 555 0102
Iris Vandenberg,Café Manager,iris@harbourroast.example,+1 555 0103
Jun Tanaka,Barista Trainer,jun@harbourroast.example,+1 555 0104
Lena Petrović,Founder,lena@harbourroast.example,+1 555 0105
```

```bash
vixl new business-card --bleed --seed 5 -o card.vixl
vixl -p card.vixl apply card.json
vixl -p card.vixl check
vixl -p card.vixl check --checks print
```

`business-card --bleed` is 3.5 × 2 in at 300 dpi with 1/8 in bleed, so the physical size is known. The sample
values are the longest you expect; they are samples only, and the merge refuses to print them by accident.
Run both checks on the template, the one copy everything else repeats.

## 2. Validate, then impose

<!-- docs-test: continue -->
```bash
vixl merge card.vixl --data staff.csv --out cards-print.pdf --size letter --gutter 0.25 --registration --dry-run
```

The dry run writes nothing. It validates every row and returns the layout, which is worth reading before the
first real run:

```text
"rows": 5, "valid": 5, "invalid": [],
"layout": {"item": {"trim": [3.5, 2.0], "bleed": 0.125},
           "grid": {"cols": 2, "rows": 4, "per_page": 8, "gutter": [0.25, 0.25]}, "pages": 1}
```

A row that fails names its row number, column and layer: text that overflows a fixed box, a character no font can
draw, a missing image, a column the template has no variable for
([validation](../output/imposition.md#validation)). If any row fails, nothing is written.

<!-- docs-test: continue -->
```bash
vixl merge card.vixl --data staff.csv --out cards-print.pdf --sheet-document cards-sheet.vixl --size letter --gutter 0.25 --registration --slug "{template} · rows {first}-{last} · sheet {page}/{pages}" --check design
```

`cards-print.pdf` is the press file: exact page size, crop marks at every cut, registration targets, a slug line,
and text that is still text. `cards-sheet.vixl` is the same sheets as an editable document.
`--check design` adds the design checks to every row. The sheet options are in the
[sheet spec](../output/imposition.md#the-sheet-spec).

## 3. Proof

A soft proof shows the sheet through the press profile, on screen, before any ink:

<!-- docs-test: continue -->
```bash
vixl -p cards-sheet.vixl export cards-softproof.png --proof --icc press.icc
```

If the printer wants CMYK, export the sheets with the same profile, as `vixl -p cards-sheet.vixl export
cards-cmyk.pdf --cmyk --icc press.icc --ink-limit 300` ([color and print](../finishing/color-and-print.md)).

Then put everything a reviewer needs on one page:

<!-- docs-test: save proof.json -->
```json
{"items": [{"path": "card.vixl", "label": "Template"},
           {"path": "cards-print.pdf", "label": "Print PDF, sheet 1"},
           {"path": "cards-softproof.png", "label": "Soft proof through press.icc"}],
 "output": "review/cards-proof.html", "title": "Business cards, print run 1", "decisions": true}
```

<!-- docs-test: continue -->
```bash
vixl workflow proof --request proof.json
```

`review/cards-proof.html` is one file that works offline: thumbnails that enlarge, each file's size and colour
mode, the check findings of the template, and approve/reject with a note per item
([proof pages](production.md#proof-pages)). Email it, or attach it to the ticket.

## 4. Sign-off

The reviewer opens the page, chooses approve or reject per item and presses **Download decisions (JSON)**. A static
page cannot write files, so they send that file back. Save it beside the page:

<!-- docs-test: save review/cards-proof-decisions.json -->
```json
{"proof": "Business cards, print run 1", "page": "cards-proof.html", "generated": "2026-12-11T16:24:08+00:00",
 "decided": "2026-12-11T17:02:11.000Z",
 "items": [
  {"id": "item-1", "path": "card.vixl", "label": "Template", "decision": "approved", "note": ""},
  {"id": "item-2", "path": "cards-print.pdf", "label": "Print PDF, sheet 1", "decision": "approved",
   "note": "OK to print 250 of each"},
  {"id": "item-3", "path": "cards-softproof.png", "label": "Soft proof through press.icc", "decision": "approved",
   "note": ""}]}
```

Record the approval on the template, under the approver's name:

<!-- docs-test: continue -->
```bash
vixl -p card.vixl approve --author "Lena Petrović"
```

This stores how the template looks now in `card.vixl.approval/`, a small folder to commit with the document. From
here on every ordinary `check` compares against it
([approved baselines](production.md#approved-baselines)).

## 5. Package for the printer

<!-- docs-test: continue -->
```bash
vixl package --files cards-print.pdf --source card.vixl --decisions review/cards-proof-decisions.json --out cards-run-1.zip --name "harbour-roast_cards.{ext}"
```

The zip holds the PDF, `SHA256SUMS`, the check report, a proof page and a `manifest.json` that ties them together:

```text
"validation": {"files": 1, "validated": 1, "needs_review": 0},
"visual_review": {"status": "approved", "approved": 1, "pending": 0, "rejected": 0},
"outcome": {"state": "validated", "review": "not_required"}
```

That outcome is the sign-off you can show: the file's checksum, the revision of the template it came from, the
checks that passed and the reviewer's decision, in one place. A rejected file is held and left out; without a
decisions file the outcome stays `needs_review`.

## 6. A change after sign-off

Someone joins, or a title changes. Edit the CSV and repeat the merge recorded in the sheet document:

<!-- docs-test: continue -->
```bash
vixl merge --rerun cards-sheet.vixl
```

That is a data change: the template still matches its approval, and the new PDF needs a new proof and package.
A change to the template itself is caught by the next check, with no extra step:

```text
approval.changed  warning  review
canvas changed: 0.6% of its approved preview differs since Lena Petrović approved it on 2026-12-11T16:24:19+00:00;
review it, then approve again (vixl approve) or revert
```

A package made from the changed template reports the file as `needs_review` instead of `validated`, so an old
decision cannot carry a new design to press.

## What to check

1. Both checks on the template pass before the merge.
2. The dry run: `valid` equals `rows`, and the grid is the one you expect.
3. The proof page itself, by a person: names, accents, bleed, the soft proof's colour.
4. The package result: `outcome.state` is `validated` and `visual_review.status` is `approved`.
5. Before a reprint: `vixl -p card.vixl check` has no `approval.changed` finding.

## What it costs

Measured on Vixl 0.36.1 with five rows, on a shared 4-core Linux container: the merge took about 1 s and every
other command less. The time that matters is the reviewer's. A merge takes at most 5,000 copies and 500 sheets
([limits](../output/imposition.md#notes-and-limits)).

For an agent this is about ten calls: the recipe, two checks, the merge twice (dry run, then real), the soft
proof, `proof`, `approve` and `package`.

## Limits, and what stays with people

- **The decision travels by hand.** The proof page downloads a JSON file; getting it back (email, a ticket, a
  shared folder) is your process. So is who is allowed to approve: `--author` records a name, it does not verify
  one.
- **Check the template, not the sheet.** The sheet document's crop marks, registration marks and slug sit in the
  margin on purpose, and the standard checks report them as outside the safe area. For the same reason, give
  `package` the template as `--source`.
- **One file per package on this route.** `package --files` names files from their source document, so two exports
  of the same source (an RGB and a CMYK PDF) need a package each.
- **A soft proof is a simulation.** It depends on the profile you give it. A contract proof on paper is still the
  printer's.
- The merge PDF is RGB with vector text. CMYK comes from exporting the sheet document.

## Evidence

- [Name badges from a spreadsheet](https://github.com/jxburros/VixlExamples/blob/main/evals/tool-comparison/runs/T07/claude-V/round2/REPORT.md):
  brief T07 of the tool comparison, round 2: one more badge and a new sponsor colour as a CSV edit and a re-run of
  the merge, with the [print PDF](https://github.com/jxburros/VixlExamples/blob/main/evals/tool-comparison/runs/T07/claude-V/round2/badges-print.pdf).
- [SOLSTICE SIGNAL print poster](https://github.com/jxburros/VixlExamples/blob/main/explorations/01-print-concert-poster/README.md):
  print checks, soft proofs through a SWOP profile and a CMYK PDF with an ink limit, and what the proof showed.
- [Marketing pack proof page](https://github.com/jxburros/VixlExamples/blob/main/marketing/output/proof.html):
  a generated proof page with decision download (download it to open it).
- [Trading cards print sheet](https://github.com/jxburros/VixlExamples/blob/main/explorations/07-trading-cards/README.md):
  nine cards on US Letter with bleed, as a CMYK PDF and its soft proof.
- VixlExamples has no run that goes through `approve` and a package with decisions yet. Those steps were run for
  this page as written.
