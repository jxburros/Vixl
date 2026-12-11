# Check designs in CI

[Documentation home](../../README.md) · [Production workflows](production.md) · [Export guide](../output/exporting.md)

Design files change like code, so they can be reviewed like code. The repository root holds a composite
GitHub Action (`action.yml`) that checks every matching `.vixl` document, and
[PDF, SVG and image files from any design tool](#a-design-repository-with-no-vixl-documents), on a pull request with
[`vixl check --all`](production.md#checking-many-documents), the same workspace report the CLI, MCP
(`vixl_apply(workflow='check-all')`) and Python use:

1. installs Vixl (the version at the action's ref, or `vixl-version` from PyPI);
2. checks each document (design checks plus the suites attached to it, and a shared check suite when given), in
   parallel; with `group`, the members of a project group plus the group consistency checks;
3. with `changed-only: true`, checks only the documents the pull request changed;
4. with `compare-base: true`, renders each document as it is on the base branch (`git show BASE:path`) and
   pixel-diffs it against the pull request version;
5. writes a Markdown table to the job summary (errors, warnings, `fix` findings, changed pixels, status) and lists the
   findings that fail the build, and prints them as annotations on the files;
6. writes report files into `.vixl-ci/` (`formats`: JSON, Markdown, JUnit XML, SARIF, annotations), and with
   `sarif: true` uploads the SARIF to GitHub code scanning;
7. with `proof: true`, uploads a [proof page](production.md#proof-pages) (thumbnails, findings, before/after
   diffs) as the `vixl-proof` artifact.

## Example workflow

```yaml
# .github/workflows/designs.yml
name: Designs
on:
  pull_request:
    paths: ["designs/**.vixl"]

jobs:
  check:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write   # only for sarif: true
    steps:
      - uses: actions/checkout@v4
      - uses: jxburros/Vixl@v0.33.3   # pin a release tag (or a commit SHA)
        with:
          paths: designs/**/*.vixl
          profile: final          # draft | review | final | a .vixl-checks.json profile (optional)
          fail-on: ""             # empty: the profile's fail_on, else error; or error | warning | fix | review | never
          compare-base: true      # diff against the pull request's base branch
          changed-only: false     # true: check only the documents this pull request changed
          proof: true             # upload the proof page as an artifact
          formats: json junit     # report files in .vixl-ci/
          sarif: true             # findings in the Security tab and on the pull request
```

A tag such as `v0.33.3` is easy to read but can be moved to other code. For a pin nothing can change, use the
release's full commit SHA with the version in a comment, `uses: jxburros/Vixl@<40-character-sha>  # v0.33.3`, and
let Dependabot (`package-ecosystem: github-actions`) propose updates. The action itself pins `setup-python`,
`upload-artifact` and `upload-sarif` by commit SHA, and passes every input to its scripts through environment
variables, never by pasting `${{ inputs.* }}` into a shell line.

## Inputs

| Input | Default | Meaning |
| --- | --- | --- |
| `paths` | `**/*.vixl` | Globs, separated by spaces or newlines. A glob that names a PDF, SVG, PNG, JPEG, WebP, TIFF or PPTX (`exports/**/*.pdf`) checks those files, whichever tool made them |
| `spec` | (the `default` preset) | For those files: the delivery spec and design profile (`print-letter-bleed`, `instagram-feed`, `accessible-deck` …; `vixl check-file --list`) |
| `design` | `true` | For those files: `true` runs the delivery spec and the design checks, `false` the delivery spec only, `only` the design checks only |
| `group` | | A project group: its members and the [group consistency checks](studio.md#group-consistency-checks); with the default `paths`, only the members |
| `checks` | (standard checks) | `vixl check` names, space-separated (`contrast print fonts` …) |
| `suite` | | A check-suite JSON file (see [design check suites](production.md#design-check-suites)) run on every document; suites attached to a document always run (with a `profile`, the suites the profile names) |
| `fail-on` | (empty) | `error`: any error; `warning`: errors or warnings; `fix`: any finding whose action is `fix`; `review`: any fix or review finding; `never`: report only. Empty: the `profile`'s own `fail_on`, else `error`. A suite that does not pass fails at every level but `never` (under a profile, a suite that only needs review fails at `warning` and `review`) |
| `profile` | | A [check profile](production.md#waivers-and-check-profiles) (`draft`, `review`, `final`, one in the repository's `.vixl-checks.json` or the group's `profiles`): every document is checked with its checks and suites (`vixl check --all --profile`) |
| `vixl-version` | | Install `vixl-engine[pdf]==VERSION` from PyPI (0.25.0 or later); empty installs the Vixl at the action's ref |
| `compare-base` | `false` | On pull requests, render the base version and report the changed share of pixels |
| `changed-only` | `false` | On pull requests, check only the documents changed against the base branch |
| `proof` | `false` | Write `.vixl-ci/proof.html` and upload `.vixl-ci/` (proof page, reports and diff images) |
| `annotations` | `true` | Print each finding as a workflow annotation (`::error file=designs/poster.vixl,title=Vixl contrast::…`) |
| `formats` | `json` | Report files written into `.vixl-ci/`: `json` (`report.json`), `markdown` (`report.md`), `junit` (`junit.xml`), `sarif` (`vixl.sarif`), `github` (`annotations.txt`) |
| `sarif` | `false` | Write `.vixl-ci/vixl.sarif` and upload it to code scanning (needs `security-events: write`) |
| `python-version` | `3.12` | Python used to run Vixl |

Outputs: `summary` (the Markdown summary file), `report`, `junit` and `sarif` (the paths of the files written).

Run `vixl convert` once on documents saved by 0.26 or earlier ([Converting](../../reference/converting.md#convert-a-document)): the
action's Vixl reads current documents only, so a format-1 file (0.10 and earlier) is reported as could not be checked
("Unsupported project format"), and a newer one draws with today's defaults unless the conversion writes its old look
into its fields.

A document that is new in the pull request shows `new` in the Changed column. The diff is a review aid, not a
failure condition: a moved logo is meant to change pixels. To fail on visual change, run `vixl diff` yourself with
`--max-fraction`.

The JUnit file has one testsuite per document and one testcase per check and suite rule, so test reporters (for
example a JUnit report action) show each document as a suite. The SARIF file has one result per finding: the check
name (or `suite/NAME/RULE`, or `group-layout` …) is the rule, the severity is the level, the `.vixl` path is the
location and the layer names are logical locations.

## A design repository with no Vixl documents

The designs do not have to be Vixl documents. A repository that keeps the PDFs a team downloads from Canva, or the
frames it saves from Figma as SVG or PDF, can hold them to the same rules. Name the files in `paths`: each one is
checked against the delivery `spec` (page boxes, embedded fonts, colour) and
[design-checked](../output/exporting.md#design-check-a-file-from-another-tool) (contrast, smallest text, safe area,
text in the bleed). Findings name the page and the text or element, and are annotated on the file in the pull
request.

```yaml
# .github/workflows/exports.yml
name: Design exports
on:
  pull_request:
    paths: ["exports/**"]

jobs:
  check:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v4
      - uses: jxburros/Vixl@<40-character-sha>   # a release that has the spec input (0.37.0 or later)
        with:
          paths: |
            exports/**/*.pdf
            exports/**/*.svg
          spec: accessible-deck     # a preset from vixl check-file --list, or leave empty for the default
          design: true              # true | false (delivery spec only) | only (design checks only)
          fail-on: fix              # a low-contrast line of text fails the job
          formats: json junit
```

What to expect:

- **A low-contrast line fails the job.** The summary reads, for example,
  `contrast: Page 2: text “Terms apply” at 72, 300 pt contrast is 1.4:1 …; needs 3:1`.
- **`paths` decides what is checked.** The default glob finds only `.vixl` documents, so PDFs elsewhere in the
  repository are left alone until a glob names them. `.vixl` documents and outside files can share one run.
- **Images are checked against the delivery spec only.** A PNG or JPEG has no text elements to measure; the summary
  lists it under "Design not measured". Commit the PDF or SVG export beside it to check the design.
- **One spec per step.** Use two steps for two profiles, for example `print-letter-bleed` for `print/**/*.pdf` and
  `instagram-feed` with `design: only` for `social/**/*.svg`.
- **Check profiles, suites and waivers apply to `.vixl` documents**, not to outside files, which carry no rules of
  their own.

The same run locally:

```bash
vixl check --all "exports/**/*.pdf" "exports/**/*.svg" --spec accessible-deck --fail-on fix
```

## Profiles and waivers

A [check profile](production.md#waivers-and-check-profiles) says how strict a run is: `draft` fails only on errors,
`review` on any `fix` finding and on attached suites, `final` on `fix` and `review` findings with `color_vision`
and `composition` added. The repository's `.vixl-checks.json` adds or overrides profiles (and a project group's `profiles` override
both for its members), so a pull request can check sketches with `profile: draft` and a release branch with
`profile: final` from the same documents. Without `fail-on`, the profile's level decides; an explicit `fail-on`
overrides it.

Findings a document waives (`layer-intent waive`, the `waiver` operation, `waivers` in `.vixl-checks.json` or a
group's `shared.waivers`) stay in the report as informational, never fail the build and are listed under Waivers in
the summary with their reason and expiry. A waiver past its `expires` date turns its finding back on and adds an
`expired waiver` fix finding, so the build fails until someone fixes the design or renews the waiver.
`vixl check --all --no-waivers` reports every finding as if there were none.

A document [approved](production.md#approved-baselines) with `vixl approve` (its `NAME.vixl.approval/` folder, or
the group's in `.vixl-groups/`, committed with it) is held to that approval in the same run: a page or artboard that
no longer matches is an `approval` warning with action `review`, so the document is `needs_review` and fails the build
at `fail-on: warning` or `review` (the `final` profile) but not at the default `error`. The finding carries the
changed fraction; the diff image is written beside the approval in the checkout. Re-approve the document in the pull
request once the change is signed off.

## The same checks locally

```bash
vixl check --all "designs/**/*.vixl" --fail-on error
vixl check --all "designs/**/*.vixl" --profile final
vixl check --all "designs/**/*.vixl" --base origin/main --write proof=proof.html
vixl check --all "designs/**/*.vixl" --changed-since origin/main --format github
vixl -p designs/poster.vixl check --strict --json
vixl diff /tmp/poster-base.vixl designs/poster.vixl --out poster-diff.png
```

`scripts/check_documents.py` (`--paths`, `--checks`, `--suite`, `--fail-on`, `--profile`, `--base`, `--proof`,
`--work`) is kept
as a thin wrapper over the same report for workflows that call it directly.

Each local run is recorded in `.vixl-checks/history/`; `--since-last` reports the documents that newly fail since
the previous run (and whether a Vixl upgrade or an edit caused it). The action passes `--no-history`, since a CI
checkout starts empty; to track results over time, run `vixl check --all --since-last` on a schedule in a workflow
that keeps `.vixl-checks/` (for example as a cached or committed folder).

On a machine that keeps its workspace (a build server, a shared drive), `vixl watch` runs the checks itself: it
re-checks a saved document, the documents that link to a changed source, everything after a `brand.json` change, and
runs pipelines or data syncs on a schedule ([watch mode](production.md#watch-mode)). From a scheduled CI job, or
cron, `vixl watch --once` makes one pass: it compares the workspace with the state the last pass left in
`.vixl-runs/watch/` (keep that folder between runs), runs the triggers that fire and the schedules that are due, and
exits 1 when a run failed.

`vixl diff BEFORE AFTER` compares two `.vixl` documents or images (PNG, JPEG, WEBP, TIFF, SVG; PDF with the `pdf`
extra), at the first one's size, and reports `changed_pixels`, `changed_fraction` and `changed_region`. `--out`
writes the after image dimmed with changed pixels in red (`--mode side-by-side` shows before | after | diff),
`--threshold` sets the per-channel change that counts (default 8 of 255) and `--max-fraction` exits nonzero above
that share. It never replaces an existing image unless `--overwrite` is given.
SVG files must be self-contained, as for SVG appearance import: an external `href` or `url()`, a DOCTYPE or
ENTITY, scripts, more than 64 levels or 10,000 elements fail with `unsupported_svg` or `resource_limit`, and the
declared width × height is checked against the pixel limit before anything is rasterized. The same rules apply to
SVG previews in proof pages, workspace diffs, `reproduce`, `replace-across` and logo packages.

## Locking renders and exports

A render lockfile records what a document draws and what its exports are, so a later run (a scheduled job, a release
build, another machine) can say whether anything moved. Commit the lockfile next to the document:

```bash
vixl -p designs/poster.vixl reproduce --write-lock designs/poster.lock.json --export png "jpg:quality=85" pdf
vixl -p designs/poster.vixl reproduce --lock designs/poster.lock.json --export --export-tolerance 8
```

The second command re-renders every page, artboard and sampled frame, encodes the locked exports again and exits
nonzero when something differs. It names what: `page 2`, `jpg.quality`, `mp4.ffmpeg`, `pdf.icc_profile`
([reproduction](../../reference/agent-trust.md#reproduction)). Run it on the runner that built the lockfile for an exact
check, or on any runner with `--export-visual` to judge every export by its pixels.

### The limits of exact reproduction

Two runs of the same Vixl on the same machine give the same bytes. Across machines these differ, and each shows up as
`environment_drift` or as an export that is `visually_equivalent` but not `byte_identical`:

| What differs | What it changes | What to do |
| --- | --- | --- |
| Fonts: another build or version of a family, or the bundled proofing fallback standing in for a missing font | Text pixels, line breaks and every export of the page | Embed the fonts in the document (`vixl font install FAMILY`); the lockfile hashes each font file |
| Text rasterisation: FreeType, HarfBuzz and the platform's hinting | The anti-aliased edge of every glyph, so the render hash changes while the pixels look the same | Compare with a reference image and `--tolerance`, not the hash; the golden-image suite runs on Linux only for this reason |
| The platform's zlib (zlib-ng or system zlib) | PNG, APNG and PDF stream bytes, not their pixels | `--export-visual`; or build the lock and the check on one image |
| Pillow, libjpeg, libwebp, libavif versions | JPEG, WebP, AVIF and GIF bytes and slightly their pixels | Judged by pixels within `--export-tolerance`; the versions are in `environment_drift` |
| The ffmpeg and encoder version, and threading | MP4 and WebM bytes (VP9 output is not always byte-stable even on one machine) and slightly their pixels | Judged by decoded frames; `toolchain` drift names the ffmpeg version |
| An ICC profile or its file | CMYK conversions | The profile's SHA-256 is locked; keep the profile in the repository |
| Remote AI inference | Generated pixels | They are embedded assets and locked as inputs; the model call is not replayed |

A lockfile that was written by a different Vixl, Python or imaging build reports `environment_drift` first; those
differences explain the rest, and `input_drift` (the document, a page, a variable, an export setting) is what someone
changed.
