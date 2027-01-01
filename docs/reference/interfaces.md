# Python, REST, MCP, and extension interfaces

[Documentation home](../README.md) · [Getting started](../getting-started.md) · [Visual gallery](../gallery.md)

Vixl is a headless design engine for AI agents; people can drive the same interfaces.

See [spacing checks and pixel animation](../guides/motion/pixel-animation-spacing.md) for the 0.9.0 tools and API examples.

See [design tools and template production](../guides/shapes/design-tools.md) for groups, clipping, shapes, styles, artboards, CSV rendering, measurements, and the other design operations.

## Capability matrix

<!-- interface-capabilities:start -->
| Capability | REST | MCP | CLI | Python | Host |
| --- | --- | --- | --- | --- | --- |
| Documents per session | One fixed document | Multiple, inside the workspace | One active document; workspace workflows | Multiple Project instances; Session for workflows | Many workspaces under --root; documents by opaque id with a revision |
| Workflows | `act`, `check`, `drawing-report`, `effect-run`, `film-plan`, `form-fill`, `links`, `lyric-video-plan`, `organic-catalog`, `palette-check`, `plan`, `protected-edit`, `repair-layout`, `resource-get`, `resource-list`, `resource-save`, `shape-save`, `suite-use` | All 110 registered actions | All 110 registered actions | All 110 registered actions via workflows.dispatch(Session, ...) | None; documents, operations, compose, preview, check, exports and catalogs |
| AI tools | Configured local providers via /ai | Configured local providers; a second server, vixl mcp --tools ai | Configured local providers | Configured local providers | Only the studio gateway, with --provider studio: /w/{ws}/documents/{id}/ai |
| Linked files outside workspace | Forbidden | Forbidden | Explicit --allow-linked | Explicit allow_linked=True | Forbidden |
| Screen capture | Unavailable | Disabled by default; --allow-screen-capture or VIXL_ALLOW_SCREEN_CAPTURE=1 | Explicit screen-capture workflow | Explicit screen-capture workflow | Unavailable |
| Jobs | Detached timed-out calls via /jobs; no durable workflow queue | Durable workflow queue and detached calls | Durable workflow queue | Durable queue via Session/workflows | Export jobs with progress, events and expiring downloads; detached timed-out calls |
| Authentication | Optional bearer token; required beyond loopback | stdio: OS process access; HTTP: bearer token required beyond loopback | OS process access | Caller controls access | Bearer token always required |
| Per-call limits | Configurable timeout, megapixels, pages, concurrency | Configurable timeout, megapixels, pages, concurrency | Resource Limits; service flags for serve/view/mcp | Resource Limits; CallLimits for service builders | Shared-server defaults; the same flags as serve |
<!-- interface-capabilities:end -->

The workflow row is generated from the same allow-list enforced by REST and the shared workflow registry. The provider-backed MCP tools run as a second server (`--tools ai`), and screen capture requires its own opt-in. Service timeouts detach work into a job; they do not terminate the computation. Limits are opt-in unless configured in the environment.

## Python

```python
from vixl import Project, VixlError
from vixl.model import Limits

project = Project.load("poster.vixl", limits=Limits(max_pixels=16_000_000))
proposal = [{"type": "opacity", "target": "logo", "value": 0.7}]
print(project.apply(proposal, dry_run=True))
project.apply(proposal)
project.save()
```

`Project.apply(..., detail="compact")` returns changed fields keyed by stable layer ID; the Python API keeps `detail="full"` as its compatibility default.

`Project.apply(operations, *, dry_run=False, detail="full", check=None, validator=None)`: `check` means what it means
in MCP `vixl_apply`: `check=True` (or a check name or a list of names) runs the design check on the result and attaches
it as `result["check"]`, with an `outcome`. `validator` is a function called with each validated operation before the
batch runs; it raises `VixlError` to refuse one (the services pass their path and font policy here). A function passed
as `check` is an error that names `validator=`. A file an operation cannot read raises `VixlError` (`not_found` or
`io_error`) naming the operation's own `path`, not a raw `OSError`.

`Project.import_image(path=None, *, url=None, data=None, name="image", credit=None, license=None)` embeds an image from a file, bytes or an `https://` URL as a new layer and returns its id, size, bounds, `asset` and `source` (see [Import existing artwork](#import-existing-artwork)).

`Project.save(path=None, *, overwrite=False, prune_fonts=False)` writes the document. Saving to the file it was loaded from or last saved to always works; another existing `.vixl` is refused with `output_exists` unless `overwrite=True`, as `vixl new`, `vixl save` and exports do. `prune_fonts=True` first unregisters fonts no revision draws and leaves their files out, keeping undo history (`Project.prune_fonts(dry_run=True)` reports what would go; see [commands](commands.md)).

`Project.bounds(target, space="canvas")` returns a layer's `(x, y, width, height)` on the canvas, through the groups it is in (the box around a rotated outline), the same as `inspect()`'s `canvas_bounds`; `space="parent"` gives it in its parent group's content coordinates (`resolved_bounds`).

`Project.render()` returns a Pillow RGBA image; `Project.render(region=[x, y, width, height])` returns that crop (whole pixels inside the canvas), drawing only that part unless something in the document reads the whole canvas. In a notebook a `Project` displays as its rendered PNG, and `Project.show(page=None, region=None)` returns the image (optionally one page, cropped to `[x, y, width, height]`). `Project.export()` returns encoded bytes, optionally writing to a path. `Project.inspect()` returns an independent JSON-serializable state description. History methods: `undo`, `redo`, `branch`, `checkpoint`, `checkout`, `begin`, `commit`, `rollback`.

Loading does not implicitly trust linked image paths; use `allow_linked=True` only when those local file references are intended. Direct Python APIs are trusted local APIs and can import files. Exceptions expose `VixlError.code`, `.details`, and `.as_dict()`.

## REST

```bash
python -m pip install -e '.[server]'
vixl -p poster.vixl serve
```

Default binding is `127.0.0.1:8765`. OpenAPI is at `/docs`. To bind beyond loopback, configure a bearer token with `VIXL_API_TOKEN` and use `--host 0.0.0.0`. `--token-env NAME` selects a different environment variable. A token must be at least 24 characters (generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`); a shorter one is refused at startup. After 20 failed bearer tokens from one client address within 60 seconds, that address gets `429` with `Retry-After` until the oldest failure is a minute old, and its tokens are not compared meanwhile. A configured token protects all document APIs, including docs. `/view` is exempt: it serves a static, empty HTML shell, and every data call it makes needs the token. Without a token, host-header validation restricts requests to loopback names. This is a local single-user service, not a multi-tenant hosted product.

The token travels in a header, so a remote bind over plain HTTP sends it in cleartext; `serve`, `view` and `mcp --http` print a warning on stderr when they bind beyond loopback without TLS. Put a TLS reverse proxy in front, or pass `--tls-cert CERT.pem --tls-key KEY.pem` to serve HTTPS directly. `--offline` (also `VIXL_OFFLINE=1`) turns off every network access the server could make on its own: URL imports, font downloads and AI providers answer `network_disabled` (see [network access](architecture.md#trust-and-security)).

| Route | Request / result |
| --- | --- |
| `GET /document` | Inspected state |
| `GET /layers` | Layer list |
| `GET /schema` | Canonical operation batch JSON Schema |
| `POST /operations` | `{operations: [...] or operations_path: "ops.jsonl", dry_run: false, detail: "compact", check?, suites?, repair?, preview?}` → change summary (use `full` for snapshots); `check`/`suites`/`repair`/`preview` as for `vixl_apply`, the preview as `preview_base64` (and each region crop as its own `preview_base64`) |
| `GET /render` | PNG bytes |
| `POST /render` | `{variables: {title: "Hello"}}` → PNG bytes |
| `POST /validate` | `{profile: "instagram-post", rules: [...]}` → checks |
| `GET /history` | History graph and named references |
| `POST /history/{action}` | `{ref: "name", count: 1}`; undo/redo/branch/checkpoint/checkout/begin/commit/rollback |
| `POST /assets?name=photo` | Raw image bytes → imported layer; or an empty body with `url=https://…` to download one. `credit` and `license` are recorded in provenance |
| `POST /ai/{command}` | `{args: ["--prompt", "forest", "--provider", "local"]}`; uses locally configured providers |
| `POST /compose` | `vixl_apply(create=…)` fields without `path`, `exports` or `operations_path` → a dry run: steps, findings, `preview_base64` |

```bash
curl http://127.0.0.1:8765/document
curl -X POST http://127.0.0.1:8765/operations \
  -H 'Content-Type: application/json' \
  -d '{"operations":[{"type":"move","target":"logo","x":20,"y":40}]}'
curl http://127.0.0.1:8765/render -o preview.png
```

REST sessions fix the project path when launched. Operation `path` and `linked` fields are rejected (SVG path data on `shape`, `paint`, `text-layout` and `select` is allowed), and `font` accepts only a registered font name, a role (`heading`, `body`) or the name of a font installed on the server, never a file; import image bytes with `/assets` and fonts with `/fonts` or `font install`. Services do not enable third-party plugins or linked-file reads. Local AI configuration is trusted, and services can invoke it. Do not share API access with users who should not be able to use your configured AI service. Authentication is all-or-nothing; there are no per-user roles or quotas, but a shared server can bound every call (see [per-call limits](#per-call-limits)).

## MCP

The Windows installer includes MCP. The Python base package includes MCP. Give Vixl an existing workspace directory that contains the images/documents the model should edit:

```powershell
vixl mcp --workspace "C:\Users\you\Pictures\Vixl"
```

Ready-made configurations for Claude Desktop, Claude Code, Cursor, VS Code and Codex are in the README's
[Install for your agent](../../README.md#install-for-your-agent) table.

The workspace can start without any `.vixl` documents. MCP defaults to stdio using the official SDK; stdout contains protocol messages only. Configure your client to start it (escape Windows backslashes in JSON):

```json
{
  "mcpServers": {
    "vixl": {
      "command": "vixl",
      "args": ["mcp", "--workspace", "C:\\Users\\you\\Pictures\\Vixl"]
    }
  }
}
```

Several agents sharing one server (common with subagents of one session) are the usual source of mistakes: see [several agents on one server](#several-agents-on-one-server) for `--require-document` and per-client documents.

If the client cannot find `vixl` on PATH, use the absolute executable path, normally `%LOCALAPPDATA%\Programs\Vixl\bin\vixl.exe` (`C:\Users\you\AppData\Local\Programs\Vixl\bin\vixl.exe`) for the Windows installer. Restart the client after installing/updating or changing its configuration. On macOS/Linux, use your installed `vixl` executable and a workspace such as `/home/you/Pictures/Vixl`.

### Start a workspace without a terminal

`vixl start` opens the launcher, a page in your browser that is served from your own machine:

1. **Open a workspace…** opens your system's folder dialog (Finder, Explorer, or the GNOME or KDE dialog) and starts
   the folder you choose. Where there is no dialog, or it stays hidden behind other windows (**Choose on this page
   instead**), the page shows its own folder browser, which can also create a folder. **Open another…** and the
   recent list switch to a different workspace, also while one is running; the address stays the same.
2. **Designs** shows every `.vixl` file in the workspace, newest first, with a picture. Choose one to see it larger
   and turn its pages. **Save a copy as** writes a PNG, SVG, PDF or (for a document with pages) PowerPoint file beside
   the design under a name that is free. The page never changes a design, and it follows an agent's edits as they are
   saved.
3. **Connect an agent** adds Vixl to an app's MCP settings for the open workspace: Claude Desktop, Claude Code, Cursor,
   VS Code and Codex, when they are on this computer. The app then starts Vixl by itself, so the launcher does not have
   to stay open; restart the app to load the change. An app that is connected to another workspace says so and can be
   moved to this one. For any other app the page has the entry to paste, and the address for apps that connect over
   HTTP.
4. **Maintenance** checks for and installs updates, switches automatic updates on or off and goes back to the previous
   version (Windows installer; a pip, pipx or uv install shows how it is updated instead), adds Vixl to your
   applications, downloads the content packs and clears the preview cache.

While a workspace is running, the launcher serves it as `vixl mcp --workspace FOLDER --http` does, on `127.0.0.1` port
8766 (the next free port up to 8775 when that one is taken). **Stop** closes that server; the designs stay visible.
**Quit Vixl** ends the launcher.

Connecting an app changes only the `vixl` entry of its settings file and copies the file to `NAME.vixl-backup` beside
it first. A file Vixl cannot rewrite faithfully (JSON with comments, an unusual TOML layout) is left alone, and the page
says what to add by hand:

| App | Settings file |
| --- | --- |
| Claude Desktop | `claude_desktop_config.json` in `%APPDATA%\Claude`, `~/Library/Application Support/Claude` or `~/.config/Claude` |
| Claude Code | `~/.claude.json` (user scope) |
| Cursor | `~/.cursor/mcp.json` |
| VS Code | `mcp.json` in the default profile's `Code/User` folder |
| Codex | `~/.codex/config.toml` |

No terminal is needed once there is something to click:

| Install | How to open the launcher |
| --- | --- |
| Windows installer | **Vixl** in the Start menu. It runs in a minimized console window; closing that window stops the workspace. If a window with a `vixl >` prompt opens instead, the entry comes from an installer older than 0.38: updates did not change it. Since 0.39.1 Vixl mends it on that click and opens the page; before that, type `start` there or run the newest installer. |
| pip, pipx or uv, on any system | Run `vixl start --shortcut` once. It adds Vixl to the applications menu (Linux, `~/.local/share/applications/vixl.desktop`), to `~/Applications/Vixl.app` (macOS) or to the Start menu (Windows). |

The launcher refuses the home folder and a whole drive as a workspace: choose or create a folder inside. It keeps
running after you close the tab, so the agent stays connected, and opening Vixl again returns to the same page.
A recent workspace that cannot be reached, such as one on a disconnected drive, is left out of the list until it can.
With no workspace running and no page open it stops by itself after 30 minutes. The page and the server listen on
loopback only, the page's calls carry a key that is new on every run, and the page loads nothing from the network.
`vixl start --workspace DIR` starts a folder at once, `--port N` changes the first port tried and `--no-browser`
prints the page address instead of opening it. The folder dialog is `osascript` on macOS, tkinter or else
PowerShell on Windows, and `zenity`, `kdialog` or tkinter on Linux.

### The tool surface

`vixl mcp` serves seven tools in about 7,700 characters of tool list (51 tools and 67k characters before 0.27):
`vixl_document`, `vixl_apply`, `vixl_check`, `vixl_render`, `vixl_export`, `vixl_reference` and `vixl_job`. Each
advertises a few typed fields plus `options`; the exact fields of every operation, every action's options and the
long explanations come from `vixl_reference`, and a validation error returns the schema it failed. An argument a tool
does not advertise is folded into `options` and validated against the chosen action, so `vixl_render(max_width=200)`
and `vixl_render(options={max_width: 200})` are the same call. See
[MCP tool surface](mcp-toolsets.md) for the design, the measurements and the ratchet that keeps it from growing.

### Two servers: design and AI

`vixl mcp` serves the design tools; `vixl mcp --tools ai` serves the provider-backed tools (`vixl_ai_*`,
`vixl_models_list`) plus `vixl_document`, `vixl_render` and `vixl_job`, so the AI server can find layers and check its
results (`--planner` adds `vixl_ai_plan`).

```json
{
  "mcpServers": {
    "vixl": {
      "command": "vixl",
      "args": ["mcp", "--workspace", "C:\\Users\\you\\Pictures\\Vixl"]
    },
    "vixl-ai": {
      "command": "vixl",
      "args": ["mcp", "--workspace", "C:\\Users\\you\\Pictures\\Vixl", "--tools", "ai"]
    }
  }
}
```

Give both the same workspace. Every edit is saved immediately and each server reloads a document that changed on disk (writes are serialized with file locks), so an image generated through `vixl-ai` appears in `vixl` on its next call. AI tools take `document=` or use the document opened with `vixl_document(action='open')`. Leave out `vixl-ai` when no AI provider is configured.

Existing `vixl --project /absolute/path/poster.vixl mcp` configurations still work: they open that document and use its parent directory as the workspace. You can also pass `--workspace` explicitly; the starting project must be within it. Without `--workspace` or `--project`, `vixl mcp` uses the folder of the document `vixl open` remembered, and refuses (`unsafe_workspace`) when that folder is your home folder or a filesystem root; a Python `Session()` with neither a path nor a workspace refuses the same folders as its current directory. The server prints its workspace on stderr when it starts.

### Tools and workflow

Vixl is designed to be driven mainly by agents. The intended loop is: `vixl_reference(BRIEF)` once (the create object, layout slots, operation fields, craft notes, checks and export call for that kind of work) → create or open a document → `vixl_apply(operations=[…], check=true, preview=true)` in atomic batches, each of which edits, checks and returns a preview (use `dry_run` to test) → fix the `fix` findings → `vixl_export`. `vixl_check` and `vixl_render` on their own are for closer tests and looks (measurements, a `region` at real size, a comparison), not for every batch. For a new piece whose content is known, `vixl_apply(create={…})` runs that whole chain in one atomic call. `vixl_reference()` returns this loop step by step.

| Tool | Actions | Purpose |
| --- | --- | --- |
| `vixl_document` | `inspect` (default), `create`, `open`, `close`, `list`, `history`, `undo`, `redo`, `checkpoint`, `checkout`, `branch`, `begin`, `commit`, `rollback`, `compact`, `notes` | `create` makes and activates a `.vixl` from a named `size`, `width`/`height`, a `purpose` (else 1080×1080) or a `template` (with `variables`); creates missing directories; refuses overwrites. Like every surface it rolls and stores `design_defaults`, uses the palette background unless `background` is given (transparent for logos, icons and favicons), and embeds the workspace default fonts from `brand.json` (`workspace_fonts`) or else records the rolled pairing, which the first batch with text installs from the font cache or network; the result names the size, background and fonts chosen and why (see [Safe variety](../guides/layout/safe-variety.md#new-documents)), and `verbose: true` adds the whole rolled direction. With a `purpose`, or a named size that implies one, the result also has `start`: the rolled `layout`, its `slots` with a hint each, the `rolled` palette, mode, type scale, density and alignment a sparse `layout-apply` inherits, the `margin` and `safe_area` in pixels, `other_layouts` the purpose prefers and the `next` call; no purpose (or `house_style: "off"`) returns no `start`. `inspect` gives the canvas and one line per layer with resolved `[x, y, w, h]` bounds (`verbose`: every stored field; `object`: one object's tree). `list` shows workspace paths and the open documents. `history` lists revisions newest first; `compact` discards undo history and drops unused embedded files (`dry_run` first). `notes` lists, adds (`text`) or resolves (`resolve`) human review notes. |
| `vixl_apply` | a batch, `create={…}`, `workflow=ACTION` | Atomic edits: `operations` inline or `operations_path` (a workspace `.json` array or `.jsonl` file, errors cite the line); `defaults` (`{font, fill, stroke, size}`) fills the batch's creation operations that leave the field open, reported under `normalized`; a `create-many` item (`{prototype, rows}`) expands into one operation per row. Items are operations or session steps (`import-image` from a workspace file, base64 bytes or a public `https://` URL with `credit`/`license`; `import-document` for SVG, a PDF page or a Figma file; `import-font`; `font-pair`; `font-install`; `style-use` for a catalog style; `roll`), all applied to one candidate that is saved only when every item succeeded. Every result has an `outcome` ([outcome states](agent-trust.md#outcome-states)) and, when there are any, `warnings` and `normalized`; `detail` is `brief` (default), `compact` (or `verbose`) or `full`. `check` (true or check names) adds a `check` block listing every `fix` finding, every composition finding and the findings on the touched layers (at most 20; `omitted` counts the rest) and `regions`, the two weakest regions; `suites` runs the document's check suites; `repair` applies the built-in repair map; `preview` (true or `{page, region, max_width, max_height, time, isolate, overlay, focus, regions}`) adds a PNG and, with `check`, real-size crops of the regions. All of them also work with `dry_run`, and are skipped with a `review_skipped` note when the edit took more than half the inline wait (40 s unless [set](#per-call-limits)). `create` builds a new piece ([below](#build-a-piece-in-one-call)); `workflow` runs a production action with its `request` ([production](../guides/automation/production.md)). |
| `vixl_check` | `design` (default), `validate`, `measure`, `spacing`, `spatial`, `pixels` | `design` finds problems without looking: findings carry a stable `rule`, `layer_ids`, `measured` actual versus expected, a `severity`, an `action` (fix, review, informational) and for fix findings a suggested `repair` (canonical operations, applied only with `repair=true`); `offset`/`limit` page them; `profile` picks checks and suites; waivers are reported as informational ([diagnostics](agent-trust.md#actionable-findings), every check in `vixl_reference('checks')`). `validate` runs rules and saved suites against a profile; `measure` samples rendered colour, channel statistics and contrast; `spacing` is a pass/fail equal-gap check; `spatial` answers relations, gaps, alignment, margins, guide offsets, hit tests, free regions and snap operations; `pixels` shows a pixel layer as character rows. |
| `vixl_render` | `preview` (default), `compare`, `timeline`, `timeline-inspect`, `animation`, `animation-inspect` | A bounded preview-resolution PNG: `region` zooms (up to 8×), `page`, `time` (a timeline frame), `proof` (CMYK soft proof), `simulate` (colour-vision deficiency), `isolate` (one object on the canvas background, zoomed to its ink), `overlay` (runs `vixl_check` and outlines each fix finding). `compare` shows two revisions side by side or as a red diff, plus the changed region. `timeline` gives one frame or a contact sheet of keyframed motion and `timeline-inspect` its tracks; `animation` and `animation-inspect` do the same for saved frames (sprites, pixel art). |
| `vixl_export` | `file` (default), `batch`, `animation`, `timeline`, `audio`, `icons`, `character` | Full-resolution PNG, JPEG, WEBP, TIFF, AVIF, SVG, PDF, ICO, HTML, PPTX or PSD (format from the extension), CMYK for print, or the document's drawn font as TTF, OTF or WOFF ([making a font](../guides/text/custom-fonts.md)); returns file metadata only ([formats](../guides/output/exporting.md), `vixl_reference('exports')`). `batch` writes several files (`targets`, `defaults`) after opening every target's document: a missing embedded asset, image variable, font or an export over the call limits fails the batch naming the target before any file is written; `timeline` and `animation` write GIF, APNG, WebP, MP4/WebM, sprite sheets or PNG ZIPs; `audio` mixes the audio tracks to WAV; `icons` writes a favicon/Apple/Android/Windows set into a folder; `character` saves one character library. The kind follows the extension and the document unless given. |
| `vixl_reference` | topics `start` (default), `guide`, `operations`, `workflows`, `capabilities`, `sizes`, `layouts`, `fonts`, `brushes`, `styles`, `looks`, `color`, `roll`, `palettes`, `templates`, `containers`, `guidance`, `objects`, `house-style`; or a tool name with actions (all but `vixl_job`), a kind of work, a guidance name (`checks`, `exports`, `batches`, `testing`, `finishing` …) or a free-text brief | The start-here recipe; what to make for a kind of work or free-text brief (approach, operations, layouts, looks, styles, an example, motifs, a `create` object and `first_build`: the loop, canvas, layout slots, operation fields, craft notes, checks and export call, so a first build needs no other lookup); exact operation schemas (`name=[types]`); a tool's actions and options; catalogs of sizes, layouts, typefaces and pairings, brushes, styles, looks, palettes, templates and object kinds; colour tools; a rolled direction; every guidance text. Text that is not a topic is looked up as a kind, then a guidance name, then matched as a brief. |
| `vixl_job` | `status`, `result`, `cancel`, `list` | Follow a long call; see [long calls](#long-calls-retries-and-progress). |

`vixl_reference('operations', name=[…])` returns each operation's one-line `description`, every field with a JSON type and a description,
and `examples` for the common ones (gradients, glows, shadows, radial repeats, layouts, palettes …). `tools/list` stays lean: it carries
types and constraints only.

Every document tool accepts an optional `document` path. Up to 8 documents stay open per server; addressing one with `document` does not change the active document. When several documents are open, a call without `document` is refused with `ambiguous_document` unless the active document unambiguously belongs to the calling connection (see [several agents on one server](#several-agents-on-one-server)). Every result names the document it acted on (`"document": "poster.vixl"`; previews add a text line after the image), so a call that landed on the wrong document is visible.

For example, create `poster.vixl` at 4000×3000, import `photo.jpg` as `photo`, apply `[{"type":"move","target":"photo","x":20}]` with `check=true, preview=true`, then export `poster.png`. File paths refer to the machine running Vixl; a client without access to that file system can send image bytes with `data_base64` instead.

Relative and absolute paths are accepted within the workspace. Paths escaping it, including symlinks to outside directories, are rejected. Export refuses existing files unless `overwrite: true` is supplied; a `.vixl` destination is accepted only for a portable object document (`isolate`). `vixl_document(action='create')` (also with a template) and `vixl_export` create missing directories inside the workspace (nothing outside it is ever created). Operation `path` and `linked` fields remain unavailable (checked after alias normalization); use an `import-image` step. `font` (and `display_font`, rich-text span fonts and `font=` in rich-text Markdown) is accepted in `vixl_apply` batches: a font registered in the document (`font-pair`, `font-install`, `import-font`, or a `font-register` earlier in the same batch) or a role, or the family, style or PostScript name of a font installed on the server, which is embedded on use. Installed fonts are read only from the host's fixed font sources (fontconfig, the Windows font registry, the platform font folders and the operator's `VIXL_FONT_DIRS`), never a directory or path a client supplies; a face whose embedding permission is `restricted` or `preview-print` is refused, since the client receives the document, and `VIXL_SYSTEM_FONTS=off` (or `extra`) on the server limits them. A file path or an unknown name is refused with `forbidden`/`missing_font`, listing the registered names and the install tools and suggesting close installed families. Services do not enable third-party plugins or linked-file reads.

### Build a piece in one call

When the agent already knows the size, the layout and its copy, the look and the operations, `vixl_apply(create=…)` replaces
the create → apply → check → preview → export round trips:

```json
{"path": "launch/card.vixl", "size": "instagram-post", "font_pairing": "ibm-plex-serif-sans",
 "layout": {"name": "hero-statement", "title": "Ship it", "subtitle": "Release notes inside", "seed": 7},
 "look": {"look": "grain", "target": "background"}, "style": "swiss",
 "operations": [{"type": "shape", "shape": "ellipse", "name": "dot", "x": 900, "y": 80, "width": 60, "height": 60, "fill": "@accent"}],
 "check": true, "suites": "composition", "preview": true,
 "exports": ["launch/card.png", {"path": "launch/card.pdf", "color_space": "cmyk"}]}
```

The `layout`'s `image` and `images` slots take a workspace path or an `https://` URL as well as an asset id, so a
meme or photo card is one call (`{"name": "meme-top-bottom", "image": "memes/cat.jpg", "title": "…"}`). Paths stay
inside the workspace and URLs go through the same fetch policy and byte and pixel limits as `import-image`; the
layout step lists what it embedded under `imported` (path or url, sha256). A `background` is kept when a layout runs:
it becomes the layout's background role, with the text and accents chosen to read on it (`transparent` keeps the
layout from painting one); a layout's own `colors.background` or `transparent` wins. A `style` shapes what the call
leaves open: the alignment its text-align rule asks for, its first palette (unless the workspace brand sets one), a
dark mode when it asks for a dark background, and, without `font_pairing`, workspace fonts or a layout `font`, its
first font pairing (a pairing that cannot be downloaded is noted under `fonts` and the call goes on). The layout step
reports these under `from_style`, so `check` with the style's rules passes on the result.

The steps run in that order on an unsaved document. The `.vixl` is written only when every step succeeded and the
exports only after it; a failed export removes the document and the files the call wrote. Export targets (the
`vixl_export(kind='batch')` options) are validated before anything is built, so an existing file fails at once. An error keeps
the normal schema (`error`, `message`, `field`, `operation_index` …) and adds `step`: `request`, `create`, `fonts`,
`layout`, `style`, `look`, `operations`, `check`, `suites`, `preview`, `save` or `export`. `suites` runs check suites in
the same call, like `suites` on a batch: a starter suite name such as `composition`, a list of names, or `true` for
the suites the operations attached with `suite-set`; each is reported under `suites` with its status and the rules
that did not pass. `strict: true` turns `fix` findings into a `check` failure and a failed suite into a `suites`
failure (nothing saved); `dry_run: true` builds, checks and previews without writing (`path` optional). The
result lists `steps`, the layout's seed, blanks and notes, the check findings, the suites, the saved `document` and the `exports`,
followed by the preview image. Like `vixl_document(action='create')`, a saved compose makes the new document the active one
(`active_document: true`); when another document was active, a warning names it, since later calls without
`document=` now edit and export the composed piece. Like other heavy tools it becomes a job after ~40 s (or at once with `as_job`) and takes
`request_id`.

The same request works as `vixl compose --request req.json [--preview p.png]`, as `vixl.compose.run(workspace, **request)`
in Python, and as `POST /compose` on REST, where it is a dry run (no `path`, `exports` or `operations_path`: that server
serves one fixed document) returning the findings and `preview_base64`.

### Forgiving input and actionable errors

Model-written operations are normalized before validation, the same way in every interface, and each rewrite is reported under `normalized` in the result so the agent learns the canonical form:

- type and key spellings: `rect`/`circle`/`triangle` (→ `shape`), `add-text`, `drop_shadow`, camelCase and kebab-case keys, `font_size`, `fill`/`color`, `layer`/`layer_id` → `target`;
- values: opacity is 0–1 everywhere and `"70%"` is read as 0.7 (a bare `70` is an error suggesting both spellings); CSS `rgb()`/`rgba()` with 0–1 alpha, and with channels outside 0–255 clamped as CSS does (`rgb(300, 0, 0)` → `#ff0000`); style setting aliases (`offsetX` → `dx`);
- geometry: `x`/`y` accept `"center"` and `"N%"`, `width`/`height` accept `"N%"` (of the canvas, or of the parent group);
- layers: `targets` with one entry on a single-layer operation → `target`; a lone `target` on `group`/`distribute`/`pathfinder` → `targets`.

Errors are JSON: `{"error", "message", "field", "operation_index", "operation_type", "allowed"?, "suggestions"?, "fields"?, "schema"?, "expected"?}`. Unknown layers suggest close (including case-insensitive) names and list available ones; unknown fields, enum values and operation types get did-you-mean suggestions; a failing batch names the operation that failed. The whole batch is validated before anything runs, and every invalid operation is reported in one error: the top-level fields describe the first, `errors` lists each (`operation_index`, `operation_type`, `field`, `message`, `suggestions`, at most 50), `error_count` counts them, and `message` lists them all (MCP, REST and the CLI's `ERROR:` line show the same list; `dry_run` too). Errors raised while the batch runs stop at the first. A schema error ends with `(see vixl_reference('operations', name=['shape']))`; over MCP `schema` holds the exact schema of each failing operation type (up to three) instead of that hint, `fields` lists the accepted field names and, for a wrong type, `expected` holds the field's schema. Unknown fields are rejected, never silently accepted.

A call that succeeds can still carry `warnings` (a list of strings) about the layers it changed: text or artwork cut off by the canvas edge (a small bleed is ignored), text that does not fit its `text-layout` box or spills out of its group, and valid fields that change nothing for that operation (`radius` on a plain rectangle, `angle` on a non-angled gradient, `start`/`end` next to `stops`, `stroke_width` without `stroke`). Unknown fields and invalid values are errors, never warnings. Warnings only concern the layers of that call; `vixl_check` is the complete audit. An argument the tool does not take is never silently dropped. On the six tools with `options`, an argument that is not one of the chosen action's parameters (`detial="full"`) fails with `invalid_arguments`, the closest name (`did you mean 'detail'?`) and that action's schema; on `vixl_job` and the `vixl_ai_*` tools the result gets a warning naming the argument and the closest parameter (image tools add a text line after the picture).

### Small responses and previews

Tool results are minified JSON text with no duplicated structured copy, and terse by default: a new document reports its path, canvas, seed and the fonts chosen rather than the whole rolled direction (`verbose: true` on `vixl_document` and on a `vixl_apply` batch returns the full result). Advertised schemas omit pydantic titles and collapse optional fields; operation fields and rarer options come from `vixl_reference`. The provider-backed planner (`vixl_ai_plan`) is served only by `vixl mcp --tools ai --planner`, because the calling agent already plans its own edits.

The default `detail: "brief"` apply response over MCP returns, per stable layer ID, only what the caller cannot already know: new layers as `added`/`name`/`type`/`bounds` (plus a shape's `content_bounds`, and a text layer's `ink_bounds` and `baseline` so text can be aligned without another call), changed layers as the list of changed field names plus their resolved `bounds`, removals, `warnings` and `normalized`; state other than layers is listed by name under `also_changed`. Numbers are rounded to 2 decimals. Brief lists at most 25 added layers and 50 changed and 50 removed layers; the rest are counted under `changes.layers_omitted`, `changed_omitted` and `removed_omitted` (`{count, by_parent, sample, more}`), and per-layer `defaults` records past 25 under `defaults_omitted`, so a 1,000-layer batch returns about 6 KB instead of 440 KB. The other text metrics (`line_bounds`, `baselines`, `ascent`, `descent`, `cap_height`, `x_height`) come from `detail: "compact"` or an inspect. `detail: "compact"` (the REST/CLI default) returns the **new** values of changed fields and the main content of new layers; `detail: "full"` returns before/after snapshots. Python's `Project.apply` accepts all three. `detail: "ack"` (MCP) is the shortest: `{ok, head, changed: N, changed_layers, warnings}`, where `changed_layers` names up to 25 of the layers and, with `check`, `check` holds the verdict and one short entry (`rule`, `action`, `layers`, `message`) per finding that asks for a fix or a review. A check result over MCP leaves out what repeats from call to call: `summary` when `top` already holds every group, and the names of the checks when the default set ran (`checked.checks` reads `default (17; …)`). `vixl_reference('sizes')` without `name` or `category` returns a compact index, `{category: {name: [width, height]}}` (about 5 KB instead of 21 KB); `name` takes several words that must all match the name, description, category or pixels (`'square social'`, `'1080x1080'`) and returns the full entries. `vixl_check(action='measure')` summarizes channels as percentiles unless `histogram: "full"`.

Preview defaults: **1024×1024 maximum and 1 MiB of encoded PNG data** for `vixl_render` (a `vixl_apply` preview defaults to 512 px wide and is capped at 512 KB), preserving transparency and aspect ratio. Previews render a geometrically scaled copy of the document (JPEG sources decode at reduced scale), so a 24-megapixel document previews in a fraction of a second. Every layer edge (and every copy of a `repeat`) lands on a whole preview pixel, so layers or tiles that meet in the full render still meet in the preview and no seam appears between them; documents with canvas-sized effect selections fall back to a full render. `region: [x, y, w, h]` (pixels or percentages) zooms into part of the canvas. File export always uses full resolution unless a scale/profile is requested.

**Placing parts by coordinates.** `vixl_render(rulers=true)` draws a grid over the preview with every line labelled by its document coordinate (the step is chosen for about ten lines; `rulers=50` sets it), and `bounds=true` (or a list of layer names) outlines each layer's box labelled `name x,y WxH`; the result also lists the step and the boxes as numbers. Both keep absolute coordinates under `region`, work in a `vixl_apply` preview (`preview={rulers: true, bounds: true}`), in `POST /preview` and in Python (`vixl.proxy.preview_png(project, rulers=True)`), and are drawn on the preview only: the document and its exports never change. [A worked example](../guides/shapes/vector-paths.md#build-an-object-from-coordinates) builds a multi-part object this way.

### Long calls, retries and progress

An MCP client typically gives up on a call after about 60 s, while the server still finishes the work and saves it. Vixl runs every tool call in a worker thread (a slow render no longer blocks other calls or the heartbeat) and turns a slow call into a job:

- **Automatic jobs.** A call that is still running after `VIXL_MCP_INLINE_SECONDS` (default 40, `0` disables; `--call-timeout` or `VIXL_CALL_TIMEOUT` replaces it, see [per-call limits](#per-call-limits)) returns `{"status": "running", "job": "job_…", …}` while it carries on. Poll with `vixl_job`. `vixl_render` answers inline and is never turned into a job.
- **Under load.** Calls run on `VIXL_MCP_WORKERS` threads (default 32). When more calls are in flight than there are workers, a new call waits proportionally less (inline seconds × workers ÷ calls in flight, at least 2 s) before it becomes a job, so a call stuck behind others is not lost to a client timeout. Job pointers and `vixl_job` report `queued` (still waiting for a worker), `wait_ms` (time spent waiting for a worker) and, in pointers, `queue_depth` (calls waiting). The server holds at most `VIXL_MCP_WORKERS` running plus `VIXL_MCP_QUEUE` (default 64) waiting calls, and never more than the 100 jobs it remembers, so every call it holds can become a job. The next call is refused at once with `limit_exceeded`, `limit: max_queue` and `retryable: true`: retry it after a few seconds. `vixl_job` calls run on their own small pool (8 running, 64 waiting), so polling is never stuck behind the calls it follows.
- **`as_job: true`** on the heavy tools (`vixl_apply` with its batches, steps, `create` and workflows, `vixl_check`, `vixl_export`, the `vixl_ai_*` tools) starts the call as a job and returns its id at once.
- **`vixl_job(action, id, wait)`:** `status` reports `queued`/`running`/`completed`/`failed`/`cancelled` with `progress` (`wait=20` blocks up to that many seconds, at most 50, so one call replaces a polling loop); `result` returns the call's normal result under `result` (or `error`); `cancel` stops a queued job, or a running one at its next checkpoint (a batch of operations is atomic, so a cancelled batch changes nothing; timeline exports stop between frames); `list` shows recent jobs, including calls that timed out on your side. The server remembers the last 100 jobs in memory (a finished job makes room for a new one; a queued or running job is never forgotten); durable workspace jobs from `vixl_apply(workflow='submit')` use the same tool with their 32-character ids. A durable job, `pipeline-run` and `check-all` can also report their end to a webhook (`notify: {url, secret_env}`, signed, to hosts allowed in `.vixl/notify.json`; see [completion webhooks](../guides/automation/production.md#completion-webhooks)).
- **Retries: `request_id`.** The mutating tools (`vixl_document`, `vixl_apply`, `vixl_export`, the AI tools) accept an optional `request_id` (1–64 characters). Repeating a call with the same id returns the first call's recorded result with `"replayed": true` instead of applying twice; if the first call is still running, the repeat waits briefly and then points at its job. An id reused with different arguments is an error (`request_id_conflict`), and a call that failed is not remembered, so its retry runs. The store keeps the last 64 ids per document (512 overall), in memory.
- **Progress.** A client that sends a progress token receives `notifications/progress` while operation batches (one tick per operation), timeline exports (one per frame) and batch exports (one per file) run. Once a call has become a job, read its `progress` with `vixl_job`; a timeline export's progress also has `timing`: `elapsed_s`, `eta_s` (estimated seconds left) and the last frame's `setup_ms` (sampling the timeline) and `raster_ms`.
- **Profiling.** With `VIXL_PROFILE=1` in the server's environment every JSON result carries a `render_profile` (per-layer draw times, cache hits, misses and writes, incremental renders; see [troubleshooting](../troubleshooting.md#find-out-why-a-render-is-slow)); an image result gets it in the text note after the picture. The REST server adds it to JSON bodies and, summarised, to the `X-Vixl-Profile` header of every response. Both servers keep a document's render caches when they reload it after it changed on disk.

Recommended pattern for agents: send heavy calls with a fresh `request_id`; if one times out or returns a job, call `vixl_job(action="result", id, wait=30)` (or `list` when you never saw the id) instead of resending, and resend with the same `request_id` only if the result says it failed.

### Per-call limits

A server shared by several people or agents can bound what one call may cost, so one oversized render cannot starve the rest. `vixl serve`, `vixl view` and `vixl mcp` take the same flags (or environment variables). A server other machines can reach (`serve` or `view` with a non-loopback `--host`, and `mcp --http`) starts with defaults: a 120 s timeout (REST only; MCP keeps its 40 s inline wait), a 600 s hard timeout, 40 megapixels, 200 pages and as many concurrent heavy calls as the machine has cores (at least 2). A loopback `serve`/`view` and a stdio `mcp` limit nothing unless one is set. A value of `0` turns one limit off, and `--no-call-limits` drops every default:

| Flag | Environment | Limit |
| --- | --- | --- |
| `--call-timeout S` | `VIXL_CALL_TIMEOUT` | Seconds a call runs inline. A REST call still running then answers `202` with `{"status": "running", "job", "poll", "result_url"}` and a `Location` header; `GET /jobs/{id}?wait=20` reports `running`, `completed` or `failed` (with `error`), and `GET /jobs/{id}/result` returns what the call would have returned (the file, the JSON or the error; `409` while it runs). `GET /jobs` lists recent jobs. For MCP it replaces `VIXL_MCP_INLINE_SECONDS` (default 40). The call itself goes on. |
| `--call-hard-timeout S` | `VIXL_CALL_HARD_TIMEOUT` | Seconds after which a running call, detached or not, is cancelled: it stops at its next checkpoint (between layers, pages, frames, export targets and check families) with `cancelled` and a message naming the limit, and an operation batch is then not applied. A REST job reports `cancelled`. |
| `--max-megapixels N` | `VIXL_MAX_MEGAPIXELS` | Lowers the pixel limit (`--max-pixels`) for canvases, imports and frames to N million, and caps the pixels one export renders: canvas × scale² × pages written as images (vector PDF, SVG, PPTX and HTML count one page). |
| `--max-pages N` | `VIXL_MAX_PAGES` | Pages one export writes (a PDF, PPTX or HTML deck, or a contact sheet). |
| `--max-concurrent N` | `VIXL_MAX_CONCURRENT` | Heavy calls running at once per workspace, background jobs included: exports, renders, previews, checks, operation batches, imports (`/import`), image and font uploads (`/assets`, `/fonts`), compose, workflows and provider calls (MCP: the tools that take `as_job`, and `vixl_render`). A call over the cap is refused at once; an MCP `vixl_render`, which cannot become a job, first waits for a free slot for up to the inline time (40 s) and is then refused with `retryable: true`. Inspection and catalog calls are not counted. |

A call over a limit is refused before it renders with `limit_exceeded` and its `limit` (`max_megapixels`, `max_pages` or `max_concurrent`), `value`, `maximum` and a `hint` (REST: status `413`, or `429` with `Retry-After` for concurrency). REST runs heavy calls on 16 worker threads with at most 16 more waiting; the next one gets `503` with `Retry-After` and `limit: max_queue` (`retryable: true`). The same holds for imports and uploads: they run on those workers, become a job after the timeout and stop at the hard timeout like any heavy call. MCP bounds its calls the same way (see [under load](#long-calls-retries-and-progress)). `vixl mcp --http` also limits each request body to the asset limit as base64 plus 1 MiB (about 86 MiB with the default 64 MiB asset limit; set `VIXL_MCP_MAX_BODY_BYTES` for another value): a larger body gets `413 resource_limit` before the MCP SDK reads it. `GET /limits` (REST) and `vixl_job(action="list")` (MCP, under `limits`) report the values a server runs with and, under `source`, where each came from (a flag, an environment variable, `default` or `unset`); `GET /limits` also reports the network policy under `network` (`offline`, `fetch_hosts`, `private_addresses`, `proxy_resolves`).

The durable workflow queue (`submit`, `work`, `start`; MCP, CLI and Python) has its own quotas, on by default (`0` turns one off): 64 unfinished jobs (`VIXL_QUEUE_MAX_JOBS`), 4096 MB of queue storage (`VIXL_QUEUE_MAX_MB`), one worker process per queue, and finished jobs deleted after 7 days (`VIXL_QUEUE_RETENTION_DAYS`). A submission over a quota is refused with `limit_exceeded` and `limit: max_pending_jobs` or `max_queue_mb` ([queue quotas](../guides/automation/production.md#queue-quotas)).

```bash
vixl serve --call-timeout 30 --call-hard-timeout 300 --max-megapixels 50 --max-pages 40 --max-concurrent 2
```

### Regular expressions from callers

The hard timeout stops a call at its next checkpoint, and a thread inside one regular-expression match never
reaches one: with Python's backtracking `re`, a pattern such as `(a+)+$` against a long run of `a` would keep its
CPU and its workspace slot for hours. So a service bounds every pattern a caller sends: selector `name_regex` and
`text_regex`, the `pattern` and `forbid` of a `text` suite rule, copy-fact `pattern`s, brand.json `placeholders`
and `replace-across` with `match: "regex"`. "A service" is any MCP call, any call a REST or Host server runs under
the limits above, and everything in a `vixl serve`, `vixl view`, `vixl mcp` or `vixl host` process; the CLI and
the Python API keep plain `re`. `VIXL_SAFE_REGEX=1` bounds patterns in any process, and `VIXL_SAFE_REGEX=0` turns
the bound off on a server whose callers are all trusted.

- **Ordinary patterns run on `re`, as before.** Vixl reads the pattern and bounds the steps a backtracking match
  can take on text of n characters. Literals, classes, groups, alternation, anchors, look-around, counted repeats
  and open-ended repeats that something distinct delimits (`\d+%`, `\w+@\w+\.\w+`, `^Title.*\d+$`,
  `(foo|bar)+baz`) all pass. Each pattern gets the longest text it may be matched against inside a budget of
  under a second: effectively no limit for a pattern without open-ended repeats, a few thousand characters
  for a typical one, a few hundred for a `.*` between two other parts.
- **Patterns with no bound are refused** unless RE2 is installed: back-references, a repeat inside a repeat that
  can split the same text in many ways (`(a+)+`, `(\w+\s*)*`), alternatives inside a repeat that start alike or
  can match nothing (`(a|ab)+`), an optional part inside a repeat that what follows could also match
  (`(ab?b)+`), and a repeat of something that can match nothing (`(a?)*`). The error (`invalid_operation`,
  `invalid_suite` or `invalid_request`, as for an invalid pattern at that place) says which, with suggestions.
- **Selectors** match against the first 2,000 characters of a name or text, so a selector pattern must be
  bounded for that much; one that is not (`\d*\d*\d*x`) is refused when it is sent, whatever the document holds.
  A leading `.*` is dropped first, since it cannot change whether a search matches.
- **Suites, facts, placeholders and replace** read whole texts. Text longer than a pattern's limit fails the call
  with `resource_limit` (`pattern`, `characters`, `maximum`) instead of running unbounded.
- **With RE2**, both refusals go away. Install the optional extra on the server:
  `pip install 'vixl-engine[re2]'` (the `google-re2` package). RE2 matches in time linear in the text, so Vixl
  uses it for a pattern `re` cannot bound and for text past a pattern's limit; everything else still runs on
  `re`, so results do not change with the install. RE2 has no look-around or back-references (a pattern that
  needs both RE2 and those is refused), and its `\b` is ASCII; `\w`, `\d` and `\s` keep their Unicode meaning.
- Each match is also a checkpoint: a call past its hard timeout stops between two matches.
- `GET /limits` and `vixl_job(action="list")` report the mode under `caller_regex`: `bounded`, and `linear_engine`
  (`"re2"` when the extra is installed, else `null`).

### Several agents on one server

The server keeps documents loaded in one shared cache, but the **active document is per MCP client session**: with Streamable HTTP each connected client opens, creates and closes documents without moving anyone else's active document. A client session is a connection, not an agent: a stdio server has exactly one client connection, so subagents of one parent agent share one active document there, and MCP carries nothing that tells them apart. So a call without `document=` uses the active document only when it unambiguously belongs to the caller:

- A connection that has created, opened or addressed (with `document=`) **one** document that is still open uses it, whatever other connections have open.
- A connection that has touched **two or more** documents it has not closed gets no default: a call without `document=` is refused before it does anything.
- A connection that has chosen **none** gets the document the server was started with only while that is the only open document; with several open it is refused too.
- A **stateless** HTTP client (MCP protocol 2026-07-28, offered with the 2.x SDK) has no connection to remember a document for, so every call after the one that created or opened it needs `document=`; without it the call fails with `document_required` (`ambiguous_document` when several are open), naming the open documents. Clients that use the `initialize` handshake, and every stdio client, keep their active document.

```json
{"error": "ambiguous_document", "field": "document", "documents": ["infographic.vixl", "poster.vixl"],
 "message": "2 documents are open (infographic.vixl, poster.vixl) and this call did not name one. … Pass document= with the .vixl path you mean.",
 "suggestions": ["document='infographic.vixl'", "document='poster.vixl'"]}
```

Pass `document=`, or close documents with `vixl_document(action='close', document=…)` until this connection has one left. Closing the active document makes this connection's previous document active, never another connection's. Further safeguards:

- `vixl mcp --require-document` (or `VIXL_REQUIRE_DOCUMENT=1`) makes `document=` mandatory on every document tool: there is no active document to fall back to, and a call without it fails with `document_required`. `vixl_document(action='create')`/`open` still work and name the document in their result.
- Every result names the document it acted on (`document`), so a mistake shows up in the first response.
- Pass `document=` on every call, with `request_id` on mutating ones.

For many agents at once, run one `vixl mcp --http` server they all connect to (each gets its own active document and the calls share one worker pool and job store) rather than one stdio server per agent; raise `VIXL_MCP_WORKERS` when results come back as `queued` jobs (and `VIXL_MCP_QUEUE` when calls are refused with `limit: max_queue`). Calls on different documents run in parallel; calls on the same document wait for each other, so agents that work on separate documents do not slow each other down.

### Typed AI tools

These call your [configured providers](providers.md) with named fields, without CLI flags:

- `vixl_ai_generate(prompt, mode, width, height, seed, name, provider, model, negative_prompt, strength)`; mode is `generate`, `inpaint`, or `img2img`. Supply both dimensions or neither. Inpainting needs a selection.
- `vixl_ai_remove`, `vixl_ai_content_aware_fill`, `vixl_ai_select_subject`, `vixl_ai_remove_background(layer)` and `vixl_ai_select_object(label)`.
- `vixl_ai_analyze(capability, query, provider)`; capability is `describe`, `detect`, or `ocr`. Detections return `objects[].box` as `[x, y, w, h]` document pixels for every provider.
- `vixl_ai_upscale(layer, scale)`, `vixl_ai_regenerate(layer, prompt, seed)`, `vixl_ai_extend(prompt, left, right, top, bottom, seed, name)`.
- `vixl_ai_plan(prompt, apply, operations, image, target, region)` only with `vixl mcp --tools ai --planner`. The request carries brief schemas for a shortlist of at most eight operations (`operations` names them; otherwise they are matched from the prompt), the document summary around `target` or `region` and, with `image="auto"`, no image for a text or variable edit and the target's region otherwise (`none`, `region`, `full`); a plan that fails validation is requested once more with full schemas. The result reports the request size, the provider's token usage and its cache reads ([providers](providers.md#http-gateway-contract)).

Provider capability limits still apply. Local provider settings and credentials remain on the server. Layer provenance is available through verbose inspection (`vixl_document` with `target` and `verbose: true`, or `vixl ai info LAYER`). `vixl_models_list(provider, capability, refresh)` lists the models a configured provider offers.

### Session performance and consistency

REST and MCP retain loaded projects between calls. A file fingerprint (identity, size and high-resolution modification/change times) triggers a fresh load when an external edit is detected. Edit candidates share immutable history and the content-addressed render and decoded-image caches, so an edit costs roughly the same at revision 10 or 2,000. Thread and interprocess locks serialize edits; saves retain optimistic revision checks and atomic replacement, and store image assets without recompressing them. Failed edits, provider calls or saves discard the cached instance before the next access.

### REST additions

`POST /check` (same options as `vixl_check`; `sample` is `"worst"` or a CSV path inside the workspace, and a path outside it answers `403 forbidden`), `POST /preview` (`max_width`, `max_height`, `max_bytes`, `region`, `isolate`, …; returns PNG) and `POST /compare` (`before`, `after`, `mode`, `isolate`; returns the summary plus `image_base64`). The CLI takes `--isolate LAYER…` on `compare` and on `apply --preview`. The REST service is bound to its one document and rejects a `document` field. `/check`, `/measure` and `/spacing`, like `/export`, `/preview` and `/compare`, answer `400` for a field they do not read and name it.

The remaining routes mirror `vixl_check` and the saved-frame tools: `POST /measure` and `POST /spacing`, `GET /pixels/{target}`, `GET /animation`, `GET /animation/frame/{name}` and `POST /animation/export`; `GET /workflow/schema` and `POST /workflow/{action}` serve the fixed-document workflow allow-list shown in the [capability matrix](#capability-matrix); `GET /typefaces`, `GET /typefaces/installed` (fonts installed on the server, by `query`, `limit` and `styles`; no file paths), `GET /typefaces/pairings`, `POST /typefaces/pair`, `POST /typefaces/install` and `GET /roll` cover fonts and a rolled direction; `GET /limits` and `GET /jobs` report the [per-call limits](#per-call-limits) and detached calls.

## Hosting Vixl

`vixl host` serves documents in many workspaces to another program, such as AI Server Studio. `vixl serve` is one
document for one person; the host is one process for a host application that holds a bearer token and keeps its own
users apart by workspace. [Run Vixl as a service](../guides/automation/run-as-a-service.md) is the short setup page:
the image, the volume, the token, the limits, a health check and what not to expose.

```bash
python -m pip install 'vixl-engine[server]'
export VIXL_HOST_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
vixl host --root ./host-data --offline
```

**Container.** `ghcr.io/jxburros/vixl:VERSION` (and `VERSION-full` with ffmpeg) runs `vixl host --root /data
--offline --bind 0.0.0.0` as an unprivileged user, read-only apart from `/data` and a tmpfs `/tmp`, with the content
packs built in; pass the token as `VIXL_HOST_TOKEN` or `VIXL_HOST_TOKEN_FILE` (see [container
image](releases.md#container-image)).

**Windows.** The installer can register a per-user `Vixl host` scheduled task for AI Server Studio, on loopback with
a generated token named by `%LOCALAPPDATA%\Vixl\host.json` (see [Vixl host for AI Server
Studio](releases.md#vixl-host-for-ai-server-studio)).

**Startup.** `--root DIR` holds one folder per workspace (created when missing; the home folder or a filesystem
root is refused). The default address is `127.0.0.1:8767`; `--port` changes the port and `--bind ADDR` the address.
`vixl host --schema` prints the API contract and exits.

**Authentication.** Every request, on loopback too, needs `Authorization: Bearer TOKEN`, and the host refuses to
start without a token. It reads `VIXL_HOST_TOKEN` (`--token-env NAME` names another variable) or a file:
`--token-file FILE`, also `VIXL_HOST_TOKEN_FILE`, which wins over the variable. The token rules and the failed-token
throttle are those of [REST](#rest): at least 24 characters, and 20 failures from one address in a minute answer
`429`. There is no origin check, since the caller is a program, not a browser page. On a loopback bind the `Host`
header must name a loopback address (else `400 forbidden_host`); with `--bind` set to another address it is not
restricted. A non-loopback bind
over plain HTTP prints a warning: put a TLS proxy in front, or pass `--tls-cert` and `--tls-key`.

**Offline.** `--offline` (also `VIXL_OFFLINE=1`) turns off every network access for the process: URL imports, font
downloads (the font cache still works), content-pack downloads and AI providers answer `network_disabled`, and
third-party plugins cannot be enabled (`vixl --plugins host --offline` is refused).

**Workspaces.** Routes under `/w/{ws}/` act in the folder `ROOT/ws`. A workspace name is 1-64 characters from
`a-z`, `0-9`, `-` and `_`, so it cannot name a parent folder or an absolute path; the folder is created on first use
and must resolve inside the root (a symlink out of it is refused with `403 forbidden`). Each workspace keeps one
session with its documents loaded; the host keeps the 16 most recently used and reloads the others when they are
next called (everything is saved after every call).

**Errors.** Every error, including a wrong route or a malformed body, answers one shape:
`{"code", "message", "hint", "layer_id"?, "details"?}`. `layer_id` names the layer an error is about; `details`
holds the rest of the error's fields (`field`, `limit`, `revision` …). Status codes: `401 unauthorized`,
`403 forbidden` or `network_disabled`, `404 not_found`, `409 revision_conflict` or `request_id_conflict`,
`410 expired`, `413 resource_limit` (a body over the limit) or `limit_exceeded`, `429` when too many calls run at
once, `503` when the host's queue is full, and `400` for the rest.

**Limits.** The host starts with the [per-call limits](#per-call-limits) of a server other machines can reach (a
120 s inline timeout, 40 megapixels and 200 pages per call, concurrency by CPU count, a 600 s hard timeout) and
takes the same flags (`--call-timeout`, `--max-megapixels`, `--max-pages`, `--max-concurrent`,
`--call-hard-timeout`, `--no-call-limits`). JSON bodies are limited to 1 MiB, uploads to 64 MiB. Image uploads
(`.../assets`) and artwork imports (`.../import`) are heavy calls like operations and checks: they count against
`--max-concurrent`, answer `202` with a job after the inline timeout and are cancelled at the hard timeout.

| Route | Request / result |
| --- | --- |
| `GET /host/info` | `{vixl, host_api: 1, capabilities: {pptx, pdf_import, ffmpeg, ai}, limits, job_ttl, offline, network, workspaces}` |
| `GET /host/health` | `{ok: true, warm}`; `warm` is true once a workspace has been used |
| `GET /host/schema` | The API contract, as `vixl host --schema` prints it |
| `GET /w/{ws}` | `{workspace}`; creates the workspace folder |
| `GET /w/{ws}/documents` | `{workspace, documents: [{id, path, revision, created, updated, name?}]}` |
| `POST /w/{ws}/documents` | `{name?, size?, width?, height?, purpose?, brief?, template?, variables?, background?, dpi?, orientation?, bleed?, seed?, variety?, house_style?, font_pairing?, workspace_fonts?, request_id?}` → `201` and the document state at revision 1 |
| `POST /w/{ws}/documents/import?name=` | A `.vixl` file as the body → `201` and its state at revision 1 |
| `GET /w/{ws}/documents/{id}?max_layers=500` | `{id, revision, canvas, head, layer_count, pages, layers: [{id, name, type, parent, visible, bounds, text?}], truncated}` |
| `GET /w/{ws}/documents/{id}/blob` | The saved `.vixl` bytes, with `X-Vixl-Revision` |
| `POST /w/{ws}/documents/{id}/operations` | `{operations, dry_run?, detail?, check?, preview?, suites?, repair?, if_revision?, request_id?}` → the change summary with `revision` (`preview_base64` when asked) |
| `POST /w/{ws}/documents/{id}/assets?name=&credit=&license=` | Raw image bytes → the imported layer and `revision` |
| `POST /w/{ws}/documents/{id}/import?format=svg\|pdf\|psd&name=&page=&dpi=&svg_mode=` | SVG, PDF or layered PSD bytes imported as layers → `revision` |
| `POST /w/{ws}/documents/{id}/compose` | `vixl_apply(create=…)` fields without `path`, `exports`, `operations_path` and `overwrite`, plus `if_revision?`, `request_id?` → the steps, findings, `preview_base64?` and `revision`; the composed piece replaces the document (`dry_run: true` only previews) |
| `POST /w/{ws}/documents/{id}/preview` | `{page?, region?, max_px?: 1024, max_bytes?: 1048576, variables?, artboard?, comp?, time?, proof?, simulate?, guides?, values?, show_fields?, isolate?, views?, exploded?}` → PNG, with `X-Vixl-Revision`, `X-Vixl-Width` and `X-Vixl-Height` |
| `POST /w/{ws}/documents/{id}/check` | `vixl_check` fields (`checks`, `profile`, `suites`, `repair` …) → `{outcome, passed, counts, findings: [{rule, check, severity, action, message, layer_id, layer_ids, page}], checked}` and `revision` |
| `DELETE /w/{ws}/documents/{id}?if_revision=` | `{deleted, revision}`; removes the working copy |
| `POST /w/{ws}/documents/{id}/exports` | `{format, options?, request_id?}` → `202 {job_id, status, revision, poll, events, download}`; `options` are the REST `/export` fields |
| `POST /w/{ws}/documents/{id}/ai` | `{command, args, if_revision?, request_id?}` (`ask`, `generate`, `ai`, `select`, `detect`, `ocr` and their words and flags) → the command's result with `revision`; only with `--provider studio`, else `501 provider_not_configured` |
| `GET /w/{ws}/brand` | `{workspace, digest, brand, kit}`: the workspace brand.json, its summary and digest; `404 not_found` without one |
| `PUT /w/{ws}/brand?if_digest=` | brand.json or a Design Profile (`schemaVersion: 2`) → `{workspace, digest, brand, kit, source, unmapped}`; written to `ROOT/ws/brand.json` |
| `GET /jobs/{id}?wait=` · `GET /jobs/{id}/result` | A job's status: an export, or a call that outlived the timeout (`202` with `job_id`); `result` is what that call would have answered |
| `GET /jobs/{id}/download` | The export's file, with its media type, file name and `X-Vixl-Revision`; `409 job_running` or `job_failed`, `410 expired` |
| `GET /jobs/{id}/events` | Server-sent events: `progress` while the job runs, then one `job-complete` |
| `GET /catalog/{kind}` | `sizes`, `palettes`, `typefaces` (with pairings), `layouts`, `briefs`, `guidance`, `looks`, `styles`, `checks`: the `vixl catalog export` section; `guide?brief=&seed=`: the guide for a brief, as REST `/guide`; `capabilities`: `{host, interfaces}`; `operations?name=text&name=shape`: those operations' field schemas; `tools?profile=studio`: a tool profile |

**Documents.** A document has an opaque id (`d_` and 8 hex digits) and lives at `ROOT/ws/ID.vixl`; the index
`ROOT/ws/.vixl-host/index.json` maps ids to files and holds each document's revision. Ids belong to their
workspace. Every route wraps the same `Session` methods as MCP and REST: creation rolls the design defaults as
`vixl_document(action='create')` does (`brief` picks the first size the brief suggests unless a size is given),
`import` loads the file under the [archive budgets](#archive-parsing-budgets), operations go through the service
policy (no file paths, linked files or plugin enabling; fonts by registered name or role), and `assets` and
`import` take raw bytes only, never a URL.

**Revisions.** Each document has a whole-number revision, 1 when it is created and one more after every change
that succeeds (a dry run changes nothing). Every answer carries it. Send `if_revision` with a change to make it
conditional: when another change came first the host answers `409 revision_conflict` with the current revision in
`details.revision`, and applies nothing.

**Compose, preview and check.** `compose` runs the same chain as `vixl_apply(create=…)` (create, fonts, layout,
style, look, operations, check, preview) and replaces the document with the piece, keeping its canvas size unless
the request gives `size`, `width`/`height` or `purpose`; exports go through export jobs (below).
`preview` renders a page (`page`: a number, or `all` for a contact sheet of every page), a `region`
(`[x, y, width, height]` in pixels or percentages) or the whole canvas at most `max_px` on its longer side, and
steps the size down until the PNG fits `max_bytes` (65,536-4,194,304), as `vixl_render` does. `check` answers each
finding with its `rule` (`bounds.cut-off`), `severity`, `action` (`fix`, `review`, `informational`), `message`,
`layer_id` (the first layer it is about, or null) and `page`; profiles and suites pass through, and `repair: true`
applies the built-in repairs first and raises the revision. All three count against the concurrency limit and
continue as a job after the timeout, like the REST routes.

**Export jobs.** An export always runs as a job: `POST .../exports` answers `202` with `job_id` at once, after
checking the page and megapixel limits (`413 limit_exceeded` before anything renders). `GET /jobs/{id}` reports
`{id, kind: "export", status, progress: {done, total, fraction}, error?, revision, download, expires_at}`; the
`fraction` never goes back. The file is written to `ROOT/ws/.vixl-host/jobs/ID/` and stays downloadable for
`job_ttl` seconds after the job ends (`--job-ttl`, default 3600, reported by `/host/info`); after that the job
reports `expired`, its download answers `410 expired`, and a sweeper deletes the folder (also folders an earlier
process left). `GET /jobs/{id}/events` streams `text/event-stream`: `event: progress` with the job's progress,
then exactly one `event: job-complete` whose data is the [job-complete event](plugins.md) durable jobs send
(`{event, kind, id, status, state, counts, report, workspace, notify, error}`, `report` being the download path
and `workspace` the workspace name), and the stream ends. The same event goes once to the plugins'
`job-complete` hook. A failed export reports its error in the host shape under `error`.

**Catalogs and the studio tool profile.** The catalogs a host shows its users come from the same registries as
`vixl catalog export`, so `GET /catalog/layouts` equals that bundle's `layouts` section for the same release.
`GET /catalog/capabilities` gives this installation's capabilities and the [capability matrix](#capability-matrix)
as data. `GET /catalog/tools?profile=studio` is the set of 12 tools a host can offer its own model
(`list_documents`, `create_document`, `get_document`, `describe_operations`, `apply_operations`,
`compose_document`, `preview_document`, `check_document`, `export_document`, `get_job`, `add_image`,
`browse_catalog`): each has `{name, description, method, path, input_schema_ref, input_schema}`, with
descriptions written in the host's terms (endpoints, never MCP tool names) and input schemas built when asked from
the registries that validate the calls: the operation types, layouts, check names and export formats of the
running release. The profile text lives in `vixl.guidance.TOOL_PROFILES`.

**AI through Studio.** `vixl host --provider studio --provider-url URL --provider-token-env ENV` sends every AI
call to an AI Server Studio gateway and to nothing else: the provider is registered in the host process (never in
`providers.json`), takes every capability, refuses any other provider with `403 forbidden`, and is the one address
`--offline` still lets through. `POST /w/{ws}/documents/{id}/ai` runs an AI command on a document through it and raises
the revision when the document changed. The value of a request's `X-Call-Context` header (at most 4096 printable
ASCII characters) is echoed on every gateway call the request causes, so Studio can attribute it. Gateway refusals and
limits answer `403 provider_refused` and `429 limit_exceeded`, other gateway failures `502 provider_error`. The
gateway contract is a [proposal of Vixl's](providers.md#studio-gateway-vixl-host---provider-studio), pending Studio's.

**The workspace brand.** `PUT /w/{ws}/brand` takes a brand.json object or a [Design
Profile](../guides/layout/brands.md#design-profiles) (`schemaVersion: 2`, mapped by the brand kit plugin), validates it
as `vixl brand validate` does and replaces `ROOT/ws/brand.json`. The answer is the kit as written, its summary
(`brand`, as `vixl brand show`), `source` (`brand.json` or `design-profile`), `unmapped` (the profile paths with no
brand.json counterpart, never dropped silently) and `digest` (`sha256:` of the file). Send `?if_digest=DIGEST` to
replace only that version (else `409 revision_conflict` with the current `details.digest`). An invalid brand answers
`400` and leaves the file alone. Documents created afterwards in the workspace use the brand's fonts and palette; the
brand check reads it on every check; existing documents are not rewritten. The body may be as large as an upload, since
brand.json can embed fonts and logos.

**Retries.** A change sent with `request_id` (1-64 characters) applies at most once per workspace: sending it
again with the same body returns the first answer with `replayed: true`, a different body under the same id is
`409 request_id_conflict`, and a repeat while the first is still running points at its job. The log is the one
MCP uses (`vixl.idempotency`): the last 512 ids, 64 per document.

**A call that outlives the timeout** answers `202` with `{status: "running", job_id, poll, result_url}` and
continues as a job: poll `GET /jobs/{id}?wait=20`, then `GET /jobs/{id}/result` for what the call would have
answered (its revision included). Do not send it again; a retry with the same `request_id` points at the job.

**The contract.** `vixl host --schema` (also `GET /host/schema`, and the release asset `vixl-host-api.schema.json`)
prints the API as JSON Schema: `endpoints` names every route with its request, response, status, query parameters
and media types, and `$defs` holds the shapes (`Error`, `DocumentState`, `Job`, `JobCompleteEvent`, `ToolProfile`
…). `tests/test_host_contract.py` drives every endpoint and validates each answer against it. `host_api` (1) is in
the contract and in `GET /host/info`; it changes when an endpoint or field is removed or changes meaning, and such a
change comes with a migration note in the changelog. Adding an endpoint, a field or an error code does not change
it, so read answers leniently.

Other modules add route groups with `vixl.host.add_routes(fn)` and plugins with the `host-route` hook; each `fn`
receives `(app, host)` and its routes are behind the same token.

## Trusted extensions

Installed Python packages can register entry points:

```toml
[project.entry-points."vixl.filters"]
my_filter = "my_package:filter_image"
[project.entry-points."vixl.providers"]
my_provider = "my_package:Provider"
```

A filter receives `(rgba_image_copy, effect_dict)` and returns a same-size Pillow RGBA image. Provider classes accept `(provider_name, configuration)` and expose `invoke(capability, request) -> dict`; see the HTTP gateway contract for request/result shapes. The provider instance exposes `.name`.

Enable plugins explicitly with `vixl --plugins ...` or `vixl.plugins.enable_plugins()` in Python. Plugins are trusted Python code with the user's process privileges; they are **not sandboxed**. No plugin is imported from a project archive. Trusted operation producers and declarative resource packs are described in [studio.md](../guides/automation/studio.md). Codec, layout, validator, and asset-source entry-point categories remain future work; built-in Pillow codecs and the current validator/layout engine cover those functions today.

## New agent resources (0.11)

MCP reads resources with `vixl_reference` (`palettes`, `templates`, `containers`, `guidance`, `objects`; a template's or container's `name` reads it with its required slots and image specs), saves them with `vixl_apply(workflow='resource-save')`, creates from a template with `vixl_document(action='create', template=NAME)`, imports fonts with an `import-font` step (a workspace `path` or an `https://` `url`), and lists provider models with `vixl_models_list` (in `--tools ai`). Resource discovery needs no open document. Font paths and document destinations remain workspace scoped. `vixl_export` accepts `.svg`; operations accept registered font names while service operations continue to reject filesystem font paths.

REST adds GET `/resources/{kind}`, GET/POST `/resources/{kind}/{name}` (POST body `{"value":...}`; saved to `.vixl-resources.json` in the document's workspace, never to the user library), POST `/fonts?name=brand` with raw TTF/OTF bytes (16 MiB maximum), and POST `/export` with options such as `{"format":"SVG"}`. Export returns bytes and accepts no destination path. Python exposes the matching `vixl.resources` and `vixl.fonts` helpers. [Detailed examples and boundaries](../guides/layout/agent-resources.md).

A brand can arrive as brand.json or as a Design Profile (`schemaVersion: 2`): `vixl.brand.load_brand_or_profile(data)`
returns `(kit, unmapped)` for either shape without writing anything (a profile is read by the brand kit plugin through
the `brand-format` hook), and the `brand-import`/`brand-export` workflow actions (`vixl brand import|export
--design-profile FILE`) write one from the other. See [Design Profiles](../guides/layout/brands.md#design-profiles).

## Sizes, layouts, color, brushes and timelines (0.13)

All new editing features are ordinary operations, so `vixl_apply`, `POST /operations`, `Project.apply` and scripts use them directly. MCP adds the discovery (`vixl_reference`), timeline and icon actions listed above; `vixl_render` and `vixl_export` gain `time`, `proof`, `simulate` and print options. `icc_profile` is a workspace path in MCP.

REST adds `GET /sizes?category=`, `GET /layouts`, `GET /brushes`, `GET /guide?brief=`, `GET /styles?query=|name=`, `GET /looks`, `POST /color` (`{"action", "colors", "to"?, "scheme"?, "count"?, "amount"?, "space"?}`), `GET /timeline`, `GET /timeline/frame?time=1.5s` (PNG), and `POST /timeline/export` (`{"format", "fps", "scale", "start", "end", "background", "columns", "quality"}`; returns bytes). `POST /export` accepts `color_space`, `icc_profile_base64`, `intent`, `black_generation`, `ink_limit`, `proof`, `simulate`, `dpi`, `icon_sizes`, `time` and, for SVG, `svg_document` (`false` leaves the embedded Vixl document out), and formats `PDF` and `ICO`. `POST /preview` accepts `time`, `proof` and `simulate`.

Python: `Project.sized("letter", bleed=True)`, `project.export("flyer.pdf", color_space="cmyk", icc_profile=bytes)`, `vixl.colors` (parse, describe, harmony, scale, mix, contrast_ratio, simulate_vision, cmyk_image), `vixl.sizes` (resolve, catalog), `vixl.layouts.catalog()`, `vixl.brushes.catalog()`, `vixl.timeline` (project_at, render_at, contact_sheet, export_timeline) and `vixl.exports.export_icons`. A `project_at` frame shares the layers it does not animate with the document: treat it as read-only, or `clone()` it before editing (`prune=True` also leaves out top-level groups that draw nothing at that time). `vixl.profiling.profile()` records a render profile (`with profile() as run: …; run.report()`), and `vixl.render_cache` has `info()` and `clear()`.

<a id="pages-forms-drawings-and-lyric-videos-unreleased"></a>

## Pages, forms, drawings and lyric videos (0.19)

All editing is ordinary operations. MCP: `vixl_render` gains `page` (`"all"` for a contact
sheet), `values` and `show_fields`; `vixl_export` gains `page`, `pages`, `pdf_content`,
`fillable`, `values`, `fill_mode`, `tagged` (a [tagged PDF](../guides/output/accessibility.md#tagged-pdf)) and `presenter` and writes `.pptx` and `.html` presentations
(see [presenter](../guides/output/presenter.md)); `vixl_check` gains `page`, `deck`
settings, `sample`, and the `deck`, `form` and `drawing` families; `vixl_document(action='inspect')` lists
pages and fields. `vixl_apply(workflow=…)` adds `lyric-video-plan/build/export`, `organic-catalog`,
`form-fill`, `drawing-report` and `drawing-compare`; jobs add the `lyric-video` and `form-fill`
kinds.

PDF export is vector by default (also with `color_space="cmyk"`); the export result reports `content`, `content_reason`,
`color_space` and `page_size`, and `dpi` sizes PDF pages and PowerPoint slides alike. A PPTX result's `warnings`
name the fonts that are not embedded and must be installed where the deck is opened (`fonts_not_embedded`, with each one's fsType permission and license under `font_embedding`).

REST: `POST /export` accepts `page`, `pages`, `pdf_content`, `fillable`, `values`, `fill_mode`, `tagged` (boolean: a PDF structure tree for screen readers) and
`presenter` (HTML slide presentation options), `psd_text` (`pixels`, the default, or `editable`), `dielines` (`include`, the default, `exclude` or `only`: what happens to [dieline layers](../guides/finishing/color-and-print.md#dielines-cut-fold-and-perforation-lines); also a `vixl_export` parameter) and formats `PPTX`, `PSD` (layered, see [exporting](../guides/output/exporting.md#layered-psd-for-designer-handoff)) and `TTF`, `OTF`, `WOFF`, `WOFF2` (the document's [font design](../guides/text/custom-fonts.md)); `POST /preview` accepts `guides`, `page`, `values`, `show_fields` and `draft` (whole-pixel placement for a quicker frame); the fixed
project's workflow routes include `lyric-video-plan`, `organic-catalog`, `form-fill` and
`drawing-report`.

Python: `project.export("deck.pptx")`, `project.export("form.pdf", fillable=True)`, `project.export("report.pdf", tagged=True)`,
`project.render(page=2)`, `vixl.forms.fill` / `fill_data`, `vixl.deck.check_deck` /
`contact_sheet`, `vixl.plugins.drawing.drawing` (`clean`, `report`, `compare`, `ai_color`), `vixl.plugins.lyrics.lyrics`
(`parse_lrc`, `plan`, `build`, `export`).

Linked documents and print merge are ordinary operations and one workflow action each: `link` (create, or change with a `target`),
`link-refresh` and `link-embed` go through `vixl_apply` / `POST /operations`; `vixl_apply(workflow='links', request={})` (also `POST /workflow/links`) lists
each link's state; `vixl_apply(workflow='guides-import', request={source, colors})` reads a printer's template into role guides ([guides](../guides/layout/guides.md#a-printers-template-guide-roles)); `vixl_apply(workflow='merge-impose', request=request, document=template)` merges a CSV into print sheets and `vixl_apply(workflow='booklet-impose', request=request, document=source)` imposes a multi-page document as a saddle-stitched booklet (both MCP and CLI only:
they write files). Link sources and merge paths stay inside the workspace. See [linked documents](../guides/output/linked-documents.md) and
[imposition](../guides/output/imposition.md).

### Streamable HTTP and live review

```bash
# MCP over HTTP, for clients supporting a static Authorization header:
vixl mcp --workspace . --http --port 8766
# For a remote bind, set VIXL_API_TOKEN (24+ characters), then add --host 0.0.0.0.
# Connect to https://YOUR-HOST/mcp through your TLS reverse proxy, or add --tls-cert and --tls-key.

# Serve a fixed document and open its live viewer:
vixl -p poster.vixl view
# Or run `serve` and open http://127.0.0.1:8765/view yourself.
vixl -p poster.vixl notes list
vixl -p poster.vixl notes resolve NOTE_ID
```

HTTP MCP uses the official SDK's Streamable HTTP transport. Stdio remains the default. A session without any request
for 24 hours is closed, and its active document with it (MCP SDK releases that support an idle timeout).
HTTP and REST use `Authorization: Bearer TOKEN`, with `VIXL_API_TOKEN` (or `--token-env`)
and reject remote binds without it; the token rules and failure throttle are those of [REST](#rest). Use a TLS
reverse proxy (or `--tls-cert`/`--tls-key`) for remote access. OAuth discovery
is not implemented: clients that require OAuth, including some hosted connector setups, need
an OAuth-capable gateway. Each connected client has its own active document (see
[several agents on one server](#several-agents-on-one-server)); agents that share one stdio connection should
still pass `document` explicitly on every document tool (once a connection has several documents open, a call
without it is refused with `ambiguous_document`). Access covers the entire
configured workspace and any locally configured provider accounts.

The viewer polls once per second, showing the current PNG, layers, history, and review notes.
Each history entry shows its label, or a summary of what it did ("3 operations: text, move ×2", marked
"(squashed)" when older revisions were folded into it); the revision id is in its tooltip.
Only its empty HTML shell is public; document APIs require the token when configured. Enter
that token in the viewer; it is kept in memory, never placed in a URL or browser storage.
Notes persist in `DOCUMENT.vixl.notes.json`, separately from undo history. Agents read/add/resolve
them with `vixl_document(action='notes')`; CLI users use `notes list|add|resolve`. REST provides `GET /review`
(head, layers, history nodes each with a `summary`, and notes), `GET /notes`, `POST /notes` (`{"text":"..."}`), and `POST /notes/{id}/resolve`.

### Import existing artwork

```bash
vixl -p poster.vixl import logo.svg
# Optional PDF dependency: pip install 'vixl-engine[pdf]'
vixl -p poster.vixl import flyer.pdf --page 1 --name flyer
vixl -p poster.vixl import flyer.pdf --page 1 --svg-mode appearance --dpi 144 --name reference
vixl -p poster.vixl import design.psd --name design
vixl -p poster.vixl import photo.jpg --name hero --credit "Photo: Ana Ruiz" --license "CC0"
vixl -p poster.vixl import https://images.example.com/cat.jpg --name cat --credit "Photo: Ana Ruiz / Unsplash" --license "Unsplash License"
```

MCP: an `import-document` step in `vixl_apply` (`format="svg"`, `path="logo.svg"`), with `data_base64` instead of `path` when there is no file.
REST: `POST /import?format=svg` with raw bytes (`name` and `svg_mode` are query parameters too, and so are `font_map`, repeated as `font_map=SRC=NAME` (or one JSON object), and `install_fonts` for SVG and PDF; an unregistered target fails with `missing_font` on `font_map`). `install_fonts` is false unless given on every interface except the `vixl import` command, which turns it on for SVG (`--no-install-fonts` to stay offline): a served import does not reach Google Fonts on its own. PDF additionally accepts a one-based `page` (a non-numeric `page` is a 400); it imports the page
as editable layers (text, paths, images), or with `svg_mode=appearance` as one image at `dpi` (36–600).
Figma files import with `format=figma` (an `import-document` step with `source` set to the URL or file key, CLI `import URL --format figma`, Python `import_document(project, b"URL", "figma")`,
REST `POST /import?format=figma` with the URL or file key as the body, `page` (a name or number), `node_id` and `rasterize_unsupported` as query parameters) using `FIGMA_TOKEN` from the environment; see
[Import from Figma](../guides/images/figma.md).
A layered PSD (8-bit RGB) imports with `format=psd` (a `.psd` path picks it): image layers, groups, opacity,
visibility, blend modes and layer masks, or with `svg_mode=appearance` the file's merged image; the result lists type
layers under `text` and what was not applied under `not_applied`. See
[importing a layered PSD](../guides/output/exporting.md#importing-a-layered-psd).

Any other file, or an `https://` URL, is imported as an image layer, the same as
an `import-image` step with `url`, `POST /assets?url=…` and `Project.import_image(url=…)` in Python. A URL
download is HTTPS only, follows at most 5 redirects inside one 120 s deadline, refuses private, loopback and
link-local hosts and is size-capped (compressed answers are checked against the cap as they are decoded); the bytes must decode as an image whatever the server's `Content-Type` says (see
[architecture](architecture.md#trust-and-security)). The layer's `provenance` records
`source: {url, fetched_at, sha256, bytes}`, plus `credit` and `license` when you pass them (also for
file and base64 imports, and the `add` operation's `credit`/`license` fields). Compact inspect shows
`source_url`, `credit` and `license`; `vixl dependencies` lists them under `attributions`. Use web
images only with the rights to do so (guidance `image-rights`).

An SVG Vixl exported comes back as the document it carries (same layers, names, text, groups and effects; see
[SVG round trip](../guides/output/exporting.md#svg-round-trip)). Other SVG becomes editable layers: shapes and paths with fills,
strokes, dashes, opacity and transforms, `<text>` as live text, `<g>` as groups, gradients, embedded images, `<use>`
and class stylesheets. With the default `svg_mode="editable"` an unsupported feature (filters, masks, clip paths,
patterns …) fails before changing the document; `"auto"` draws just those elements as image layers; `"appearance"`
renders the whole SVG as one image while retaining the source. UTF-8 SVG files are limited to 16 MiB (a Vixl SVG
carrying its document, 64 MiB) and existing document resource limits. See
[importing SVG and PDF](../guides/output/exporting.md#importing-svg-and-pdf) for the details and [studio.md](../guides/automation/studio.md) for appearance
input restrictions. Imports never fetch external resources. Element IDs (or `data-layer` names and Inkscape labels)
become layer names.

### Source folders, emoji, app packages and capture (0.24)

`vixl pack` / `vixl unpack` convert between a `.vixl` and a readable source folder; Python has the same `pack` and
`unpack` in `vixl.project_folder` ([commands](commands.md#reviewing-editable-projects-in-git)). The workflow actions
`emoji-list`, `emoji-get`, `emoji-template`, `emoji-settings`, `emoji-replace`, `emoji-pack-install`, `emoji-reset`,
`emoji-destinations`, `emoji-requirements` and `emoji-export` back the `vixl emoji` command ([emojis](../guides/text/emojis.md));
`app-animation-package` writes an app animation package ([animation authoring](../guides/motion/animation-authoring.md)), and
`screen-capture` captures the local desktop to PNG. They run through `vixl_apply(workflow=…)` and `vixl workflow ACTION`; the
REST workflow route, scoped to its one document, does not serve them.

### Consolidated studio workflows

`vixl_apply(workflow=…)` runs them over MCP. Workflow actions include resource-list/get/save, shape-save, suite-use, palette-check, effect-run, group-list/define/show/apply/recover, branch-list/fork/status/merge and plugin-list/install/remove. REST allows the resource/test/effect actions while retaining fixed-project scope. `vixl_export` and REST export support HTML. Full contracts and examples: [studio.md](../guides/automation/studio.md).

### Agent setup: finding the CLI and waiting for the server

An agent meets Vixl in one of three ways, and each has its own way to run the CLI:

| How Vixl is installed | The MCP server | The same CLI in a shell |
| --- | --- | --- |
| `uv tool install vixl-engine` or `pip install vixl-engine` | `vixl mcp --workspace DIR` | `vixl …` (on PATH) |
| Nothing installed; the client configuration starts `uvx --from vixl-engine==VERSION vixl mcp …` | started by the client | `uvx --from vixl-engine==VERSION vixl …`: `uvx` runs the package from its cache without putting `vixl` on PATH |
| A source checkout | `python -m vixl mcp --workspace DIR` from the environment it is installed in | `python -m vixl …`; without installing, `PYTHONPATH=$PWD/src python -m vixl …` from the checkout root (`pip install -e .` puts `vixl` on PATH) |

`python -m vixl` and `vixl` are the same program. To have `vixl` on PATH in a container or a hosted agent
session, install it in the environment's setup step (`uv tool install vixl-engine==VERSION`, or `pip install -e .`
in a checkout) rather than relying on `uvx`.

The server is ready when the client lists the seven `vixl_*` tools. A client that starts it with `uvx` downloads
the package the first time, which can take longer than the client waits before the session begins: the tools then
appear a little later, not at the first prompt. Installing the package in the setup step (or running
`uvx --from vixl-engine==VERSION vixl --version` there once, which fills the cache) makes the start immediate. While
the tools are not listed, every operation is available through the CLI (`vixl apply ops.json`, `vixl check`,
`vixl export`), which reads and writes the same documents.

`vixl guide --brief BRIEF` (MCP: `vixl_reference(BRIEF, options={"detail": "brief"})`) prints the first-step summary
of a guide: what the piece is, the first step, the operations to reach for and how to get the whole guide.

### Where files go

Every path a tool takes is relative to the workspace folder the server was started with (`--workspace`; the server
prints it on stderr at start-up). A local server (`vixl mcp` over stdio, or the workspace `vixl start` serves on loopback) also names it in its results:
`vixl_document` `create`, `open` and `list` return `workspace` with the absolute folder. A server reached over the
network (`--http`, `vixl serve`, `vixl host`) or built in Python keeps that location private and reports `"."`.

When the workspace is a Git repository, a new document whose path the repository ignores comes back with a `git`
note (`"ignored: …"`): the source would never be committed, only its exports. Create it in a tracked folder, or add
an exception to `.gitignore`. A convention that keeps a repository tidy: sources in one folder (`design/poster.vixl`)
and exports in another (`design/exports/poster.png`); both `create` and exports make missing folders.

### MCP startup requirements

Vixl runs on the MCP Python SDK 1.x or 2.x (`>=1.21.1,<3`). A fresh install gets 2.x; 1.x works the same, for an environment shared with a package that needs `mcp<2`. Tools, schemas and results do not depend on the version. Startup reports `missing_dependency` with the installed version when the SDK is incompatible; install it with `pip install 'mcp>=1.21.1,<3'`.

MCP desktop capture is disabled by default. Start the server with `--allow-screen-capture` or `VIXL_ALLOW_SCREEN_CAPTURE=1` to enable it for that server; this grants connected agents access to the interactive desktop. Capture output paths are relative to the workspace. The Python `mcp_server` and `build_server` functions accept `allow_screen_capture=True` (or `False` to override the environment).

### Archive parsing budgets

`Limits(max_load_pixels=160_000_000, max_load_fonts=64)` bounds the aggregate image pixels decoded and
font assets parsed when opening a `.vixl`. Image headers and counts are checked before any image decode
or FreeType call; individual asset, dimension, archive-byte and checksum checks still apply. Trusted Python
callers can raise these limits explicitly. Documents exceeding a budget fail with `resource_limit` and the
limit field. Undo/redo deltas preserve object key order, avoiding serialization-only diffs.

### Import budgets

The editable SVG and PDF imports charge their work while they read, so a small file cannot multiply into minutes of
parsing or gigabytes of pixels; over a budget the import fails with `resource_limit` before the work is done, and
`svg_mode: "appearance"` (one image) remains available.

| Import | Budget per import |
| --- | --- |
| SVG | 20,000 elements; 40,000 elements walked with `<use>` expanded (four times `max_operations`); 4,096 stylesheet rules and 2 million rule comparisons; 64 elements drawn as images |
| PDF | 20,000 objects, forms counted wherever they are drawn and nested at most 16 deep; 2 million path and clip segments (100,000 in one path); 8 MiB of text (1 MiB in one string); 64 runs drawn as images |
| Both | `max_load_pixels` for the embedded images decoded plus the raster fallbacks rendered (each fallback renders the whole canvas or page); an image embedded once in an SVG is decoded once |
| Vixl's own SVG | `max_load_fonts` named fonts, checked before any font is looked up; one Google Fonts lookup per style, and none unless the import has `install_fonts` |

Details: [importing SVG and PDF](../guides/output/exporting.md#importing-svg-and-pdf).

## Check verdicts and export preflight

Check results include `verdict`, `summary` (one entry per rule/action with count, up to three layers and a fix hint),
and `top` (three groups ordered by action, severity and available repair). `issues` and `by_action` remain for
compatibility. Counts cover all findings even with offset/limit. Profiles explain their `fail_on` rule in the verdict.

`Project.check(suites=["delivery"])`, MCP check options `suites`, REST `/check` and CLI `check --suite delivery`
run a library suite without attaching it. Omit suites to run attached and inherited suites; use `none` to skip.
`all` includes attached and inherited suites. A failed suite fails the overall check.

File export accepts `dry_run=true` (CLI `--dry-run`, REST query `?dry_run=1`). It returns format, pages,
megapixels, vector_pages, raster_fallback_layers, frames, duration_s, provider_calls, estimated_bytes,
within_limits and limits, and writes nothing. Page/megapixel units are the same as enforcement. Fallback layers
are a static estimate; encoded bytes are `null` because encoding has not run. Export invokes no AI providers.

Export reports and MCP previews include `last_check`: the revision, `passed`, fix/review counts, `complete`
(the check covered the whole document with at least the default checks) and, when there are any, the open findings,
the profile and the suite states; or `stale` / `not_run`. This reports the last check's scope, not an approval for
every possible export variant: an export's `outcome` takes the check's verdict only when the check is complete and
the export selects no artboard, comp, variables, values, page, time or isolated object
([outcomes](agent-trust.md)). REST file responses carry it in `X-Vixl-Last-Check`. File `strict=true` runs fresh design checks and refuses
before writing when they fail. `check_status=false` hides status; `.vixl-checks.json` can set
`export_check_status: false`. Disabling reporting does not disable strict validation.
