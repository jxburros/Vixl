# From Canva to Vixl

[Documentation home](../../README.md) · [Export guide](../output/exporting.md) · [Check designs in CI](../automation/ci.md)

Canva has no file format another tool can open, but its **PDF download** carries the design as real text, shapes
and images. That is enough for two routes: check the download as it is, or import it and keep working in Vixl.

Download from Canva with **Share → Download → PDF Print** (or PDF Standard for screen work). Leave **Flatten PDF**
off: a flattened PDF is one picture, with no text to check or edit. For print, tick **Crop marks and bleed**.

## Check a Canva download without importing it

```bash
vixl check-file flyer.pdf --profile canva-pdf-print
vixl check-file deck.pdf --profile accessible-deck
vixl check --all "exports/**/*.pdf" --spec canva-pdf-print --fail-on fix
```

`canva-pdf-print` asks for a PDF with embedded fonts and runs the print design rules: text contrast at WCAG AA,
text at least 6 pt, text kept 0.125 in inside the trim and none in the bleed. Findings name the page and the text,
so they can be fixed in Canva:
`Page 2: text “Terms apply” at 72, 300 pt contrast is 1.4:1 …; needs 3:1`.
[Design-check a file from another tool](../output/exporting.md#design-check-a-file-from-another-tool) lists the
other profiles and the limits; the [CI guide](../automation/ci.md#a-design-repository-with-no-vixl-documents) runs
the same check on every pull request.

The sizes Canva exports match Vixl's presets, so a download can also be held to a platform spec: `instagram-feed`
for a 1080 px post (PNG or JPEG: delivery fields only; add the PDF for the design rules), `print-letter-bleed` or
`print-a4-bleed` for a press PDF with bleed boxes.

## Import, edit, check and export again

<!-- docs-test: skip needs the reader's Canva PDF and its fonts -->
```bash
vixl new letter -o flyer.vixl
vixl -p flyer.vixl import flyer.pdf --page 1 --font-map "Montserrat=montserrat-700"
vixl -p flyer.vixl check
vixl -p flyer.vixl render preview.png
vixl -p flyer.vixl export flyer-final.pdf --cmyk
vixl check-file flyer-final.pdf --profile canva-pdf-print
```

1. **Import one page per document.** Into an empty document the import takes the page size and its resolution,
   so the export is the same physical size. Text arrives as text layers, vector art as paths, photos as image
   layers. For a multi-page design, import each page into its own document or onto its own
   [page](../output/slides.md).
2. **Bring the fonts.** Canva embeds subsets Vixl cannot reuse, so text uses the document's default face until a
   font is named. The import result lists every font the PDF uses under `fonts`; map each to a registered font
   with `--font-map "Family=font-name"`, or allow a download with `--install-fonts` when the face is on Google
   Fonts. Canva Pro fonts need their own licensed files.
3. **Expect image layers where Canva used effects.** Gradients with transparency, shadows, masks and clipped photos
   that Vixl cannot edit come in as images (the result's `rasterized` list says which). They look right and can
   be moved or replaced, not restyled.
4. **Check as a Vixl document.** `vixl check` now has layers to work with, so it can also repair what it finds, and
   every later change is one operation, not a round trip through Canva.
5. **Export and verify.** Export PDF, PNG or PPTX, and read the file back with `check-file`.

What does not come across: Canva animations and video, comments, brand kit links, and anything flattened on
download. The Canva file itself stays the source for people who edit there; treat the Vixl document as the
production master for variants, checks and print output.
