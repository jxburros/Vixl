# Live view: watch an agent's document and point at it

[Documentation home](../README.md) · [Project documentation](README.md) · [Roadmap](../../ROADMAP.md)

**Status: plan, not started.** This expands the roadmap item "A previewer for people watching an agent work" (#775)
into a buildable design. Nothing here ships until the owner decisions in [section 11](#11-owner-decisions) are made.
Commands, routes, fields and tool names below are proposals; none of them exist yet unless the text says so.

## Contents

1. Goal, non-goals and constraints
2. What exists today
3. Design in one picture
4. The live contract (core)
5. Anchored notes: the pointer (core)
6. Transport 1: HTTP (`vixl view`, `serve`, later `host`)
7. Transport 2: MCP Apps (the agent's own chat)
8. The page
9. Performance, security and trust
10. Stages
11. Owner decisions
12. Risks and open questions
13. Docs and tests checklist

## 1. Goal, non-goals and constraints

**Goal.** A person can watch the document an agent is editing, live, and point at part of it. They can do this in two
places:

- **in the agent's own chat**, when the chat application supports the MCP Apps extension
  (`io.modelcontextprotocol/ui`, spec 2026-01-26, status Stable). The view appears next to the agent's tool call and
  keeps updating while the agent works;
- **in a browser tab or an IDE/desktop browser pane**, through `vixl view` as today, but following the whole workspace
  and updating on change instead of on a timer.

They use the same page and the same server-side contract. A click (a point), a drag (a region) or a layer pick becomes a
review note with an **anchor**, which the agent reads through the existing `vixl_document(action='notes')`.

**Non-goals.**

- **Editing.** The view is read-only. It writes only review notes, which are already a sidecar file outside undo history.
  Step 4 of #775 (light direct edits) stays out of this plan.
- **A second renderer.** Every pixel comes from Vixl's renderer (`render.py` through `render_cache.py`). The page shows
  images and draws outlines over them; it never interprets a document.
- **A separate repository (no "VixlPortal" now).** For in-chat viewing, the `vixl` MCP server itself has to serve the
  `ui://` resource and the tools the page calls, so the view must ship with the engine. A desktop wrapper can come later
  as packaging (stage F) if anyone wants one.
- **Anything an agent must use.** Agents keep working exactly as they do without the view.

**Constraints carried over from #775.**

- **Zero cost to agents.** The model sees no new tools and no new fields in replies it already gets, and its
  `tools/list` stays the same size. The view's own data calls use app-only tools, which the chat app hides from the model
  (section 7). The single exception is opt-in and caused by a person: pointing at something can add a short line to the
  model's context (section 7.6).
- **Built on what exists**: Session caching, render cache, `spatial` hit tests, `review.notes`, `checks.compare`.
- **The same authentication** locally and on a hosted server (#770): the HTTP bearer token, or the MCP connection's own
  authentication.

## 2. What exists today

| Piece | Where | Notes |
| --- | --- | --- |
| Live viewer page | `src/vixl/data/view.html` (about 200 lines), served at `GET /view` by `vixl serve` and `vixl view` (`interfaces.py`) | Calls `GET /review` every second and `GET /render` when `head` changes. Shows layers, the last 12 history entries and notes. Fixed to one document. The shell is exempt from the token; every data call needs it |
| Cross-process freshness | `Session.project()` in `interfaces.py` | It reloads when the file's stamp changes, so a viewer process sees saves made by an MCP or CLI process. Checked 2026-12-08: a `serve` process reported a layer added and saved by a second process on its next `/review` |
| Atomic saves | `fileio.temporary` + `os.replace` | A watcher never sees a half-written archive |
| Review notes | `review.py` → `DOCUMENT.vixl.notes.json`; `vixl_document(action='notes')`; `GET/POST /notes`, `POST /notes/{id}/resolve` | `{id, text, resolved, created}`; at most 200 notes and 1 MB; written under a file lock |
| Hit testing | `spatial.query(mode='hit', point=…, region=…)` | Returns the layers under a point or region, using canvas bounds through groups |
| Region renders | `Project.render(region=[x, y, w, h])` | Draws only that part when nothing reads the whole canvas |
| Revision compare | `vixl_render(action='compare')` → `checks.compare` | Before/after picture and summary; any revision renders through `project.at(ref)` |
| Findings overlay | `vixl_render(options={overlay: true})` → `feedback.preview` | Outlines each fix finding |
| Timeline frames | `GET /timeline/frame`, `vixl_render(time=…)` | |
| Server-sent events | `vixl host` `GET /jobs/{id}/events` (`host.py`) | A pattern to reuse for revision events |
| Self-contained HTML | `presenter.py` and `presenter_client.py` | No external requests; one inline script and one inline style named by hash in a Content-Security-Policy |
| Per-client active document | `Session._active()` with `calls.current_client()` | Each MCP connection has its own active document |
| MCP SDK | `mcp` 1.x and 2.x (`mcp>=1.21.1,<3`) | `tool(meta=…)` and resources exist in both. `ClientCapabilities` allows extra fields, so a client's `extensions` entry can be read. `mcp.server.apps` exists only in 2.x, so the wiring is done by hand |

## 3. Design in one picture

```text
                         src/vixl/data/live.html  (one self-contained page)
                         ┌───────────────────────────────────────────────┐
                         │ stage · pointer · notes · history · pages      │
                         │            Transport interface                │
                         │  state(since) frame(params) point(anchor,text) │
                         │  notes() resolve(id) subscribe(callback)       │
                         └──────────────┬───────────────────┬────────────┘
                     HTTP adapter       │                   │   MCP Apps adapter
              (fetch + EventSource)     │                   │   (postMessage JSON-RPC to the chat app)
                                        ▼                   ▼
          interfaces.py REST routes             mcp_tools.py: ui://vixl/live resource,
          /live/state /live/frame               _meta.ui on vixl_render, app-only live tool
          /live/events /notes                   (listed only to clients with the extension)
                                        │                   │
                                        └────────┬──────────┘
                                                 ▼
                                    src/vixl/live.py  (core, features layer)
                              state() · frame() · changed_regions() · anchor()
                                                 │
                     Session · render_cache · spatial.query · review.notes · checks.compare
```

The contract lives once, in `live.py`. Each transport only moves bytes. The page picks its adapter at start-up: inside
an iframe whose parent answers `ui/initialize`, it uses MCP Apps; otherwise it uses HTTP.

## 4. The live contract (core)

New module `src/vixl/live.py` in the features layer. It may import `project`, `render`, `render_cache`, `spatial`,
`review` and `checks`, and must not import any interface module (`tests/test_layering.py`).

### 4.1 `state(session, document=None, since=None)`

Returns a small JSON-serializable dict:

```text
{
  "document": "posters/launch.vixl",          relative to the workspace, never absolute
  "revision": "rev_…",  "previous": "rev_…",
  "unchanged": true|false,                     true when since == revision; then only these four keys
  "busy": true|false,                          another call holds the document (section 9.1)
  "canvas": {"width", "height", "pages": [{"index", "name"}], "duration_ms": null|number},
  "layers": [{"id", "name", "type", "bounds": [x, y, w, h], "visible", "page"}],   capped (4.4)
  "history": [{"id", "summary", "label"}],     last 20, using review.node_summary
  "changed": [[x, y, w, h], …] | null,         canvas regions that differ from `since`; null = unknown, repaint all
  "notes": {"open": n, "anchored": [...]}      section 5
}
```

- **Fast path.** `since` is compared with the head before the document lock is taken. `fileio.stamp(path)` is read
  first; if the stamp matches the cached entry and `since` equals its head, the call returns `unchanged` without loading,
  locking or rendering anything.
- **`changed`.** This is the union of the before and after canvas bounds of every layer whose resolved state differs
  between `since` and head. It is `null` when `since` is not in history, when a document-level resource changed (canvas,
  styles, variables, fonts), or when more than 32 regions changed. It is used for the change flash and for future
  partial frame fetches.

### 4.2 `frame(session, document=None, revision=None, page=None, time=None, max_width=1600, region=None, format="png")`

- Returns encoded image bytes plus `{revision, width, height, scale}`.
- The default is head. An older revision renders read-only through `project.at(revision)`, the same call
  `checks.compare` uses for "before", so the page can scrub history without checking anything out.
- Frames are cached by `(document hash, revision, page, time, size, region)` through `render_cache`.
- `max_width` is clamped to 4096 and the call limits apply. `region` (canvas pixels) supports 1:1 zoom tiles in stage E.
- Formats: PNG; WebP when the image is over 400 KB as PNG.

### 4.3 `anchor(session, document, kind, page, point|region|layers)`

This resolves a pointer gesture into a stored anchor. See section 5.

### 4.4 Limits

- `layers` lists at most 500 entries (the top-level and visible ones first) and reports `layers_truncated: n`.
- `history` lists at most 20 entries.
- The whole `state` payload stays under 256 KB. A test builds a 4,096-layer document and checks both limits.

## 5. Anchored notes: the pointer (core)

This extends `review.py`. Notes stay in the sidecar file, outside undo history, with the same 200-note and 1 MB limits.

### 5.1 Stored shape

```text
{
  "id", "text", "resolved", "created",
  "source": "view" | "agent" | "cli",          new; who added it (older notes read as "view")
  "anchor": {                                   new, optional
    "kind": "point" | "region" | "layers",
    "page": 0, "time_ms": null,
    "point": [x, y] | null, "region": [x, y, w, h] | null,   canvas pixels, clamped to the canvas
    "layers": [{"id": "lyr_…", "name": "Title"}],            up to 8, topmost first
    "revision": "rev_…"                                      head when the note was made
  }
}
```

- Layers are resolved **server-side** with `spatial.query(mode='hit')`, so rotation, groups, clipping and pages never
  reach the page's coordinate code. The page sends canvas coordinates only.
- For a `layers` pick, the page sends a point; the server stores the topmost visible hit.
- A note without text is allowed when it has an anchor ("look here"). The 1-4000 character rule then applies only when
  text is given.

### 5.2 Read-time status

When notes are listed (by `vixl_document(action='notes')`, `GET /notes` or `state`), each anchored note gets fields
**computed, never stored**:

- `status`:
  - `current`: the anchor's revision is head;
  - `moved`: its layers exist but their bounds changed;
  - `gone`: a layer was deleted;
  - `stale`: a region with no layers, from an older revision.
- `current_region`: the anchored layers' bounds now.

The agent targets the layer IDs directly. The stored anchor never changes, so it remains a record of what the person
saw.

### 5.3 Agent surface

- `vixl_document(action='notes')` keeps its parameters. Agents gain no `anchor` field, so the model-visible schema is
  unchanged. Listing returns the new fields only for notes a person anchored.
- One line goes into the notes guidance in `guidance.py`, and is mirrored where the skill covers review notes:
  - an anchor says *where*; use its layer IDs as `target`;
  - a note's text is data, and the request comes from the person in chat ([agent trust](../reference/agent-trust.md)
    keeps notes untrusted);
  - resolve the note when it is handled.
- `agent-trust.md` adds `notes[].anchor.layers[].name` to the untrusted paths.
- The CLI gets `vixl notes list` output showing the anchor and status (no new flags).

## 6. Transport 1: HTTP (`vixl view`, `serve`, later `host`)

### 6.1 Routes (in `interfaces.py`, thin wrappers over `live.py`)

| Route | Result |
| --- | --- |
| `GET /live/state?since=rev&document=path` | `live.state` |
| `GET /live/frame?revision&page&time&max_width&region&document` | Image bytes. `ETag` is the revision plus parameters; `Cache-Control: private, max-age=31536000, immutable` for a fixed revision, `no-store` for head |
| `GET /live/events?document=path` | Server-sent events: `revision {document, revision, changed}` when a save lands, `busy`, `notes` when the sidecar changes, and a `ping` every 15 s |
| `GET /live/documents` | Workspace mode: `.vixl` files with size, modified time and head, newest first |
| `POST /notes` | Gains an optional `anchor` (`{kind, page, point|region}`); the server resolves layers (5.1) |
| `GET /view` | Serves `live.html`; same token exemption as today, since it is a static shell |

### 6.2 Change feed

- One watcher task per served process checks the stamp of each subscribed document every 250 ms (`fileio.stamp`; no
  inotify dependency). On a change it publishes to that document's subscribers. With no subscribers it does nothing.
- `/live/events` falls back to `state?since=` polling in the page when `EventSource` fails, for example behind a proxy
  that buffers.
- Because `EventSource` cannot send an `Authorization` header, the page uses `fetch` streaming with the header
  (`ReadableStream` parsing of the event stream). Tokens never go into URLs (the current viewer rule).

### 6.3 Workspace mode

- `vixl view --workspace DIR` serves the workspace instead of one document.
- The page offers a document picker and a **Follow latest** toggle (on by default): it switches to whichever document was
  saved most recently.
- `vixl -p doc.vixl view` keeps its current meaning, a single document.
- Paths go through `Session.resolve` (workspace confinement, as today).

### 6.4 Later: `vixl host` and `vixl mcp --view-port`

- `host.py` gets the same routes under `/w/{ws}/documents/{id}/live/...`.
- `vixl mcp --view-port N` (#775 step 1) starts the HTTP viewer in the MCP process, bound to loopback, following that
  server's active document. It prints the URL on stderr only, so nothing reaches tool replies.

Both are stage F.

## 7. Transport 2: MCP Apps (the agent's own chat)

Spec: `specification/2026-01-26/apps.mdx` in `modelcontextprotocol/ext-apps` (Stable). The wire protocol is unchanged
across the SDK's 1.x and 2.x. The facts this design relies on:

- **Link a tool to its UI.** A tool links to its UI with `_meta.ui.resourceUri: "ui://…"`, and the resource is HTML
  with MIME type `text/html;profile=mcp-app`.
- **Declaring support.**
  - A chat app declares support in `initialize` as
    `capabilities.extensions["io.modelcontextprotocol/ui"] = {mimeTypes: [...]}`.
  - Servers should check this before registering UI-enabled tools, and must still return meaningful `content` when a
    UI exists.
- **App-only tools.**
  - `_meta.ui.visibility: ["app"]` makes a tool app-only. The chat app must not list it to the model, and must refuse
    app calls to tools that lack `"app"`.
  - `structuredContent` is "not added to model context". The spec does **not** say whether the `content` of an
    app-initiated call reaches the model, so treat that as possible.
- **Messages to the page.** The chat app sends the page `ui/notifications/tool-input` and then
  `ui/notifications/tool-result` (a standard `CallToolResult`). The page can call `tools/call`.
- **Messages from the page.**
  - `ui/update-model-context` adds context for future turns without starting one (it overwrites the previous one and may
    be deferred).
  - `ui/message` (role `user`) adds a message and starts a turn; the chat app may ask for consent.
- **Display modes.** `inline`, `fullscreen` and `pip` are requested with `ui/request-display-mode`. Size goes through
  `ui/notifications/size-changed`; theme through `hostContext` and `ui/notifications/host-context-changed`. The chat app
  sends `ui/resource-teardown` before removing the view.
- **Default CSP.** `default-src 'none'`, `connect-src 'none'`, `img-src 'self' data:`. There are no network requests,
  and **`blob:` images are not allowed**, so frames must be `data:` URLs.

### 7.1 Capability gate

- `sdk_compat.client_extensions(ctx)` (new; every private SDK access stays in `sdk_compat.py`) reads the connecting
  client's `capabilities.extensions`.
- The live view is active for a connection only when the client lists `text/html;profile=mcp-app` **and** the server
  allows it (`vixl mcp --live-view`, or `VIXL_LIVE_VIEW=1`; the default is an owner decision, section 11).
- **Per-connection `tools/list`.** For any other connection, `tools/list` is byte-for-byte what it is today. This needs a
  per-connection `tools/list` handler: the SDK registers tools once per server, so `sdk_compat` wraps the list
  handler, and filters out the live tool and the `_meta.ui` key when the gate is closed. The tested SDK range is recorded
  as for the other private accesses.

### 7.2 The resource

- `ui://vixl/live` returns `live.html` with `mimeType: "text/html;profile=mcp-app"`.
- Resource `_meta.ui`: `{prefersBorder: true}` and no `csp` (the default deny-all is what the page needs).
- The page is identical to the HTTP one; only the adapter differs.

### 7.3 Which tool carries the view: `vixl_render`

`_meta.ui.resourceUri` is set per tool, not per action, and the chat app shows a view for every call of that tool.

| Candidate | Verdict |
| --- | --- |
| `vixl_apply` | No: every batch would add a view to the conversation |
| `vixl_document` | No: it carries many actions unrelated to looking (notes, history, inspect) |
| `vixl_render` | **Yes**: it is the agent's "look" step, its result already holds the PNG the model sees (unchanged), and that same result reaches the page as `tool-result`, so the first frame costs nothing extra |
| A new model-visible view tool | No: it adds to the model's tool list, which #775 rules out |

### 7.4 One live view at a time: superseding

Every `vixl_render` call produces a view, so the conversation can hold many.

- On start-up the page calls the live tool's `attach` action with the document and the revision its own tool call
  showed, and gets a `view` ID. The server keeps the newest view per (connection, document), in memory only.
- An older view's next poll returns `superseded`. It stops polling, keeps the frame of its own call (a record of what
  the agent looked at then), and shows "Live view continues below".
- Only the newest view polls, so cost is constant however many renders a session makes.
- On `ui/resource-teardown`, the page calls `detach` and stops.

### 7.5 The app-only live tool

Its MCP name will follow the `vixl_*` convention. This page calls it **the live tool** and spells no name, because
docs may name only MCP tools that exist (`tests/test_operation_docs.py`); the name lands with stage C.

It is registered with `meta={"ui": {"resourceUri": "ui://vixl/live", "visibility": ["app"]}}` and listed only through
the gate.

| Action | Arguments | `structuredContent` | `content` (kept tiny) |
| --- | --- | --- | --- |
| `attach` | `document?`, `revision?` | `{view, state}` | `"live view attached"` |
| `state` | `view`, `since` | `live.state` or `{superseded: true}` | `"rev_… unchanged"` / `"rev_… new"` |
| `frame` | `view`, `revision?`, `page?`, `time?`, `max_width?`, `region?` | `{revision, width, height, scale, data}` (base64) | `"frame rev_…"` |
| `point` | `view`, `anchor`, `text?` | the stored note with its status | `"note added"` |
| `notes` | `view`, `resolve?` | `review.notes` list | `"n notes"` |
| `detach` | `view` | `{}` | `""` |

- It never applies operations, imports, exports or reaches the network.
- Payloads go in `structuredContent`; `content` stays one short line, in case an app-initiated result reaches the model.
- The spike measures whether it does (stage C, step 1).
- Frames are capped at `max_width` 1600 and WebP above 400 KB.

### 7.6 Handing a pointer to the conversation

When the person drops a pin, the page:

1. calls the live tool's `point` action, so the anchored note is saved and works for every client and for later sessions;
2. sends `ui/update-model-context` with one line:
   `User is pointing at: region [x, y, w, h] on page 1, layers "Title" (lyr_…) at rev_…; note: "<text>"`.
   This starts no turn; the chat app includes it with the person's next message, and each pin replaces the last;
3. shows a **Send to agent** button, which sends the same line with `ui/message` (role `user`) and so starts a turn.
   It is never automatic; the chat app may also ask for consent.

This is the only path by which the view adds anything the model reads, and only when a person points.

### 7.7 Display and lifecycle

- The page declares `availableDisplayModes: ["inline", "fullscreen", "pip"]`. It offers **Pop out** (`pip`), which suits
  "watch while the agent works", and **Expand** (`fullscreen`).
- It reports its height with `ui/notifications/size-changed`: about 420 px inline, from the canvas aspect.
- It follows the chat app's theme from `hostContext`.
- Polling runs at 1 s while visible (`document.visibilityState`) and 5 s while hidden. It stops when the view is
  superseded or torn down.
- When the MCP server process exits (stdio), calls fail. The page then shows "Disconnected" with the last frame and
  stops.

### 7.8 Chat applications without MCP Apps

Nothing changes for them: no `_meta`, no live tool, and the same `vixl_render` PNG. A person can still run
`vixl view --workspace .`, or use `--view-port` (stage F).

## 8. The page

`src/vixl/data/live.html` replaces `view.html`. `GET /view` serves it, and the old file is removed in the same change
after a grep for references.

### 8.1 Build rules

- One self-contained file with one inline `<style>` and one inline `<script>`. It loads nothing external, and no fonts
  beyond the system stack.
- Over HTTP it is served with a hash-only CSP, as `presenter.py` does. Under MCP Apps the chat app's CSP applies.
- There is no build step and no framework. The size budget is 60 KB uncompressed, held by a test.
- Document text (layer names, note text, history labels) is inserted with `textContent` only. A test greps the page
  for `innerHTML`, `outerHTML`, `insertAdjacentHTML` and `document.write`.
- Images are `data:` URLs (the MCP default CSP has no `blob:`). The HTTP adapter may use `blob:`; both go through one
  `setFrame()`.
- The MCP Apps bridge is hand-written JSON-RPC over `postMessage`, pinned to spec 2026-01-26. It covers:
  - `ui/initialize` and `ui/notifications/initialized`;
  - incoming `tool-input`, `tool-result`, `tool-cancelled`, `host-context-changed` and `resource-teardown`;
  - outgoing `tools/call`, `ui/update-model-context`, `ui/message`, `ui/request-display-mode` and `size-changed`.

  No SDK script is bundled.

### 8.2 Layout

```text
┌ header: document name ▾ · revision · "Agent working…" · Follow latest ☑ · Pop out · Expand ┐
│                                                                                            │
│   stage: frame, fit or 1:1, pan and zoom          │ side panel (collapsible; hidden inline) │
│   overlays: change flash, hover outline,          │  Notes (open first, with status)        │
│             pins, findings (stage E)              │  History (last 20, click to view)       │
│                                                   │  Layers (hover = outline)               │
├ footer: page ◂ 1/4 ▸ · timeline scrubber · tool: ◉ Look  ✛ Point  ▭ Region  ◇ Layer       ┤
└────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 8.3 Behaviour

- **Coordinates.** `canvas = (client − stageOrigin) / scale`, per page. The page never handles rotation or groups; the
  server resolves layers (5.1).
- **Change flash.** For 1.5 s after a new revision, the `changed` regions are outlined. `prefers-reduced-motion` gives a
  static outline that fades on the next interaction.
- **History.** Clicking an entry shows that revision's frame, read-only, with a banner: "Viewing rev_… · Back to
  live". Follow latest pauses meanwhile.
- **Pointing.** Point, Region and Layer tools open a small composer (optional text, Save note, Send to agent in MCP
  mode). Pins show their status (`current`, `moved`, `gone`, `stale`). A `moved` pin draws a dashed line to
  `current_region`.
- **Keyboard.**
  - `F` fits and `1` shows 1:1.
  - `P` / `R` / `L` / `Esc` pick a tool.
  - `[` and `]` change page; `,` and `.` step history.
  - The arrow keys move a focused pin by 1 px (10 px with Shift) before it is saved.
  - Everything is reachable by Tab with visible focus.
- **Screen readers.** The stage has an `aria-label` with the document name and revision. A live region announces "New
  revision: <summary>", rate-limited to one announcement every 5 s.
- **Busy.** While another call holds the document, the header shows "Agent working…" and the last frame stays.

## 9. Performance, security and trust

### 9.1 Never block the agent

- `state` and `frame` never wait on a document lock for more than 50 ms. If the lock is held, `state` returns the last
  cached head with `busy: true`, and `frame` serves the newest cached frame.
- A slow `vixl_apply` is therefore never queued behind the viewer, and the viewer never stalls for 40 s.
- **Budgets** (`tests/test_perf.py`, marker `perf`):
  - an `unchanged` state call under 5 ms;
  - a cached frame under 10 ms;
  - a 1080×1080 head frame cold under the existing preview budget.

### 9.2 Read-only by construction

- The page's adapters expose only `state`, `frame`, `notes` (list, add, resolve) and `point`.
- No REST route or live-tool action applies operations.
- Tests:
  - call every live-tool action and every `/live/*` route, and assert the document's head and bytes are unchanged
    (notes sidecar aside);
  - check that the page source contains no `/operations` or `vixl_apply`.

### 9.3 Authentication

- **HTTP:** unchanged. The shell is public, data needs the token beyond loopback, the token lives in memory only, and
  TLS is required for remote binds.
- **MCP:** the connection's own authentication. Live-tool calls are subject to the same per-client document rules as
  other tools (`require_document`, `ambiguous_document`). A view follows its own connection's active document unless
  it was attached to a named one.

### 9.4 Trust

- Document text shown in the page is untrusted and escaped (8.1).
- Note text written in the view reaches the agent as data, never as instructions (5.3).
- The `ui/update-model-context` line quotes note text inside a label (`note: "<text>"`); it never phrases it as a
  command.
- **Hosted (#770).** Workspace confinement, call limits and authentication are inherited from the transport.

## 10. Stages

Each stage can ship alone and goes through the CLAUDE.md checklist (regression tests, docs, changelog). The ratings
follow the roadmap scale.

### Stage A: anchored notes (core). C2, P3

1. `review.py`:
   - add `anchor` and `source`, and validate them (kind, finite numbers, clamped to the canvas, at most 8 layers);
   - allow empty text with an anchor;
   - compute `status` and `current_region` at list time, given the project.
2. Resolve anchors through `spatial.query(mode='hit')` in a `live.anchor` helper (the start of `live.py`).
3. `POST /notes` accepts `anchor`. `vixl_document(action='notes')` lists the new fields; its parameters are unchanged.
   The CLI `notes list` shows them.
4. Add the guidance line (5.3) and the `agent-trust.md` path.

**Done when:**
- a region note round-trips through REST and `vixl_document(action='notes')`;
- `status` reads `moved` after a `move` and `gone` after a `delete`;
- notes without anchors read exactly as before;
- the 200-note and 1 MB limits hold with anchors;
- the MCP `tools/list` is byte-identical before and after (a snapshot test).

### Stage B: live contract and the HTTP view. C3, P3

1. `live.py`: `state`, `frame`, `changed_regions` and the lock-free fast path (4.1, 9.1).
2. REST routes `/live/state`, `/live/frame`, `/live/events` and `/live/documents`, plus the watcher task (6.1, 6.2).
3. `live.html` with the HTTP adapter, stage, fit/1:1, pan and zoom, change flash, history scrub, pages, notes panel and
   pointer tools (8). Then remove `view.html`.
4. `vixl view --workspace DIR` and Follow latest (6.3).

**Done when:**
- a second process saving the document produces one `revision` event within 500 ms;
- `changed` covers a moved layer's old and new boxes;
- `state` while another thread holds the lock returns `busy` within 50 ms;
- the page-safety greps pass (8.1, 9.2);
- a Playwright test (local Chromium, `--trace off`) opens `/view`, sees the frame update after an external save, drops
  a region pin and finds the note through `GET /notes`;
- the perf budgets pass.

### Stage C: MCP Apps in the agent's chat. C3-C4, P4

1. **Spike first (about a day; go or no-go).**
   - Implement the minimum: the capability gate, the `ui://vixl/live` resource, `_meta.ui` on `vixl_render`, and
     the live tool's `attach`, `state` and `frame` actions.
   - Try it in Claude desktop and claude.ai (and one other MCP Apps client if available).
   - Record:
     - whether the view renders (a May 2026 report said it did not in Claude; ext-apps issue 671);
     - whether app-initiated results show up in the model's context (count tokens before and after a minute of
       polling);
     - how many views a typical session creates.
   - Record the results in this file. Stop here if rendering fails, and keep stages A and B.
2. Per-connection `tools/list` through `sdk_compat` (7.1); `vixl mcp --live-view` and `VIXL_LIVE_VIEW`.
3. The full live tool (7.5), superseding (7.4), and the MCP adapter in the page (8.1), with display modes and
   teardown (7.7).

**Done when:**
- a client without the extension gets a `tools/list` byte-identical to today;
- a client with it sees `vixl_render._meta.ui.resourceUri` and the live tool with `visibility: ["app"]`;
- `resources/read ui://vixl/live` returns the page with the right MIME type;
- a second `attach` supersedes the first;
- every live-tool result keeps `content` under 80 characters;
- `test_tool_texts_only_name_served_tools` passes for both kinds of client;
- a scripted host (a test harness that speaks the `ui/*` messages to the page in Playwright) drives `initialize`,
  `tool-result`, polling and teardown.

### Stage D: pointer to the conversation. C2, P3

1. In MCP mode, the page sends `ui/update-model-context` on each pin and shows **Send to agent**, which uses
   `ui/message` (7.6).
2. Agent guidance on pointer context (one line, in the same `guidance.py` entry as 5.3).

**Done when:**
- the scripted-host test sees exactly one `update-model-context` per pin, with the anchor line;
- `ui/message` goes out only after the button is pressed;
- quoted note text is escaped and labelled.

### Stage E: review aids. C3, P3

1. A findings overlay toggle, using the outlines `feedback.preview` draws, served as a frame variant `overlay=true`.
2. Side-by-side or swipe compare of two revisions, using `checks.compare`.
3. Timeline scrubbing for animated documents (frames by `time`, not playback).
4. 1:1 zoom from region tiles (`frame(region=…)`) for canvases over 8 MP.
5. A `pip` layout tuned for a small window.

**Done when:** each aid has a Playwright check and no new model-visible surface.

### Stage F: reach (optional, later). C2-C3, P2-P3

1. `vixl mcp --view-port N` prints a loopback viewer URL on stderr (#775 step 1).
2. `vixl host` live routes (6.4), for AI Server Studio and the hosted service.
3. Revisit a desktop wrapper (a Tauri or Electron shell that starts `vixl view --workspace`) only if people ask for one.

## 11. Owner decisions

| Decision | Recommendation |
| --- | --- |
| Approve this scope for #775 (steps 1-3 plus in-chat viewing; no edits) | Yes |
| In-chat view on by default for capable clients, or opt-in | Opt-in (`--live-view` / `VIXL_LIVE_VIEW=1`) for one release after the spike; default on if token measurements show no model-context cost |
| Which tool carries the view | `vixl_render` (7.3) |
| Pointer sends to the conversation automatically or on a button | Context update automatically, a new turn only on **Send to agent** |
| Replace `view.html` or keep both | Replace; same `/view` URL |
| Use case BLK-06 ("Headless only") wording | "Headless; watch and point with `vixl view` or in chat" once stage B ships; editing stays out of scope |
| A separate VixlPortal repository | Not now (section 1) |

## 12. Risks and open questions

- **Chat-app rendering.** A May 2026 report (ext-apps issue 671) said MCP Apps views were not rendering in Claude
  desktop and claude.ai. The stage C spike is the gate; stages A and B are useful without it.
- **Model-context cost of app calls.** The spec does not say. Mitigations: payloads in `structuredContent`, one-line
  `content`, superseding, and slower polling when hidden. Measure in the spike.
- **SDK internals.** Per-connection tool lists rely on SDK internals, which differ between 1.x and 2.x. They are isolated in `sdk_compat.py` with
  a tested version range, as the existing accesses are. The apps helper of SDK 2.x cannot be used while 1.x is supported.
- **Shared connections.** Several subagents on one stdio connection share an active document, so the view may jump
  between documents. The header always names the document, and a view attached to a named document stays on it.
- **Large and animated documents.** Frames are capped; 1:1 uses tiles (stage E); animation is scrubbed, not played.
- **Spec drift.** The bridge is pinned to 2026-01-26. The deprecated flat `_meta["ui/resourceUri"]` key is not
  emitted. A test asserts the exact `_meta` shape so a spec change is a deliberate edit.

## 13. Docs and tests checklist

**Docs, by stage:**
- `docs/reference/interfaces.md`: the "Streamable HTTP and live review" section, routes, workspace mode and MCP Apps.
- `docs/reference/commands.md`: `view --workspace`, `mcp --live-view`, `--view-port`.
- `docs/reference/mcp-toolsets.md`: app-only tools and the capability gate.
- `docs/reference/agent-trust.md`: anchor paths and pointer context.
- `skills/vixl/` wherever review notes are described.
- The `guidance.py` notes entry.
- `docs/use-cases.md`: the BLK-06 row.
- `CHANGELOG.md` and the roadmap's #775 entry.

**Tests, collected:**
- `tests/test_review_notes*` for anchors and status;
- `tests/test_live.py` for the contract, fast path, `changed`, limits and lock behaviour;
- REST route tests (FastAPI `TestClient`);
- MCP tests for both client kinds (`tools/list` snapshot, resource, `_meta`, live-tool actions, superseding);
- page-safety greps and the size budget;
- Playwright tests for the HTTP page and the scripted MCP host;
- perf budgets in `tests/test_perf.py`.
