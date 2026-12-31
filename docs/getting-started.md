# Install and make your first design

[Documentation home](README.md) · Next: [document concepts](concepts.md)

You need Python 3.11+ or the Windows installer. A graphical display, AI account and GPU
are unnecessary for this tutorial. Commands below use a terminal; Python offers the same
operation engine. For an agent client, use the per-client table in the
[README](../README.md#install-for-your-agent) or the [MCP configuration guide](reference/interfaces.md#mcp).

**Who can use Vixl for free.** Individuals, and companies that have fewer than 100 people working for them (employees
and independent contractors together) **and** had less than US$1,000,000 in revenue in the prior tax year, in 2019
dollars adjusted for inflation. Both conditions must hold; larger companies need a commercial licence. Is Vixl open
source? No: it is source-available under the PolyForm Small Business License 1.0.0. See
[licensing](reference/licensing.md), and [Is Vixl a fit?](#is-vixl-a-fit) for the other limits.

## Install

The package on PyPI is `vixl-engine`; the command and the Python import are `vixl`:

```bash
python -m pip install vixl-engine
vixl --version
```

On macOS and Linux, `uv tool install vixl-engine` or `pipx install vixl-engine` puts the same `vixl` command on PATH
in its own environment; update it with `uv tool upgrade vixl-engine` or `pipx upgrade vixl-engine`.

On Windows, install the latest executable from [GitHub Releases](https://github.com/jxburros/Vixl/releases/latest),
then open a terminal and run `vixl --version`. The installer includes Python and automatic
updates. `vixl update --check` checks availability; `vixl update` installs it. See
[release instructions](reference/releases.md) for PATH repair and rollback.

To start a workspace for an agent without a terminal, open **Vixl** from the Start menu (Windows installer), or
run `vixl start --shortcut` once after a pip, pipx or uv install and open Vixl from your applications. The page
that opens lets you choose the folder with your system's folder dialog, connect your agent app, preview the designs in
the workspace and update Vixl; see
[start a workspace without a terminal](reference/interfaces.md#start-a-workspace-without-a-terminal).

For a source install on macOS, Linux or Windows:

```bash
git clone https://github.com/jxburros/Vixl.git
cd Vixl
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install -e '.[server,pdf]'
vixl --version
```

The core install is `python -m pip install -e .`; MCP is included. `server` adds REST and
live review; `pdf` adds PDF page import (as editable layers or one image). To update this checkout later, save your changes,
run `git pull --ff-only`, and repeat the install. Pip installs use pip-managed updates;
the bundled Windows updater is a separate installation mechanism.

For reproducible work, install an exact release rather than tracking `main` (a published PyPI version cannot be
replaced). The pin below is the newest release on PyPI; `main` may already carry a higher source version:

```bash
python -m pip install 'vixl-engine==0.33.3'
```

Latest `main` may include changes beyond the tagged release while reporting the same
package version. Record the commit with `git rev-parse HEAD` when working from source.

## Create, edit and export

Use a fresh output filename. Explicit `-p` keeps every command on the intended document.
Quote colors beginning with `#` so shells do not treat them as comments.

```bash
vixl new 800x600 --background '#18283b' -o hello.vixl
vixl -p hello.vixl text add 'Hello, Vixl' --name title --size 64 --color '#ffffff'
vixl -p hello.vixl align title center
vixl -p hello.vixl checkpoint first-design
vixl -p hello.vixl inspect --json
vixl -p hello.vixl check --checks bounds contrast
vixl -p hello.vixl render --out hello-preview.png
vixl -p hello.vixl export hello.png
```

In a terminal each command prints a short summary (`created hello.vixl  800×600  bg #18283b  seed 1234`
and the fonts it chose, `hello.vixl: check passed (bounds, contrast) — 0 errors, 0 warnings`,
`hello.vixl: exported hello.png (16.2 KB)`). When output is piped or
redirected, or you pass `--json` or set `VIXL_JSON=1`, it prints the full JSON instead, so scripts and agents always
get JSON.

You now have an editable `hello.vixl` and a PNG export. Open the PNG to inspect the actual
appearance. `check` covers the rules requested, not every possible design problem. The
bundled Noto Sans font makes proofing work offline; for finished brand work, choose a
font with `vixl font pairings` and install a pairing or import your licensed font. A new document rolls a
pairing and installs it with its first text, from the font cache or by downloading it from Google Fonts;
`VIXL_AUTO_FONTS=cache` uses the cache only, `VIXL_AUTO_FONTS=off` never installs it, and `VIXL_OFFLINE=1` turns
off every download. See
[typography](guides/text/typography.md).

Passing checks make a design correct, not finished. Before you hand one over, make a finishing pass:
check the composition (dead bands, two left margins, uneven gaps, crowded rules, clumped scatters, flat type
hierarchy), and
walk the finishing checklist that `vixl guide finishing` prints (`vixl_reference('finishing')` over MCP). Fix
what it turns up in one batch, then look at the export at its real size, not as a thumbnail.

<!-- docs-test: continue -->
```bash
vixl -p hello.vixl check --checks composition
vixl guide finishing
```

Editing commands autosave. To revise the headline and undo the change:

<!-- docs-test: continue -->
```bash
vixl -p hello.vixl text title --text 'Ready to create'
vixl -p hello.vixl render --out revised.png
vixl -p hello.vixl undo
```

## Use an atomic batch

Save this as `hello-ops.json`. Names allow later operations to address layers created
earlier in the same batch.

<!-- docs-test: save hello-ops.json -->
```json
{"operations": [
  {"type": "text", "name": "title", "text": "Hello, Vixl", "size": 64, "color": "#ffffff"},
  {"type": "align", "target": "title", "alignment": "center"}
]}
```

```bash
vixl new 800x600 --background '#18283b' -o batch.vixl
vixl -p batch.vixl apply hello-ops.json --dry-run
vixl -p batch.vixl apply hello-ops.json
vixl -p batch.vixl export batch.png
```

Dry-run reports proposed changes without saving. A failed batch commits none of its
changes. List the operations with `vixl schema`, get one operation's fields with `vixl schema text`, and individual command help with
`vixl text --help`; [operations](reference/operations.md) explains normalization and validation.

## The same design in Python

```python
from vixl import Project

project = Project(800, 600, background="#18283b")
project.apply([
    {"type": "text", "name": "title", "text": "Hello, Vixl", "size": 64, "color": "#ffffff"},
    {"type": "align", "target": "title", "alignment": "center"},
])
report = project.check(checks=["bounds", "contrast"])
assert report["passed"], report["issues"]
project.save("python-hello.vixl")
project.export("python-hello.png")
```

Python edits remain in memory until you call `save` (which, like exports, refuses to replace another existing file
unless you pass `overwrite=True`); `render()` returns a Pillow RGBA image.
[Script Vixl from Python](guides/automation/python-scripting.md) is a complete batch script (reruns, return values, images made in memory); the [interface reference](reference/interfaces.md) documents loading, history, errors and services.

## Is Vixl a fit?

Check these before you build a workflow on Vixl. Each is a decision, not a bug, and each links to the page with the
details.

| Constraint | What it means | Details |
| --- | --- | --- |
| Licence | Free for individuals and for companies under both small-business limits; larger companies need a commercial licence. Source-available, not open source. | [Licensing](reference/licensing.md) |
| No bundled models | Vixl ships no model weights: generation, OCR and the other AI steps call a provider you configure. Everything else runs offline. | [Providers](reference/providers.md) |
| 8-bit sRGB documents | CMYK is an export setting. There is no RAW development, high-bit-depth editing, spot colour, overprint or trapping control. | [Coverage and limits](reference/coverage.md#explicit-boundaries), [color and print](guides/finishing/color-and-print.md) |
| No desktop editor | Vixl is headless: agents and scripts drive it, and people review in the live viewer. | [Interfaces](reference/interfaces.md), [use cases that are blocked](use-cases.md#blocked-or-only-with-a-workaround) |
| Updates | Only the Windows installer updates itself. A pip, uv or pipx install is updated with that tool. | [Installation and releases](reference/releases.md) |
| Older documents | Vixl reads current documents only; files saved by earlier releases go through `vixl convert` once. | [Converting](reference/converting.md) |
| Pre-1.0 | Breaking changes are allowed between releases and listed in the changelog. Pin a version for reproducible work. | [Changelog](../CHANGELOG.md) |

## Continue

Choose a [campaign](tutorials/campaign.md), [chart](tutorials/charts.md),
[form or deck](tutorials/forms-and-decks.md), or [animation](tutorials/motion.md).
For an existing image, start with `vixl -p hello.vixl add photo.jpg --name photo`, then use
[design tools](guides/shapes/design-tools.md) for positioning, masks and effects. An SVG, a PDF page or a Figma
frame comes in as editable layers with `vixl import` ([importing SVG and PDF](guides/output/exporting.md#importing-svg-and-pdf),
[Figma](guides/images/figma.md)), and the `.vixl` format itself is documented in [file format](reference/file-format.md).
