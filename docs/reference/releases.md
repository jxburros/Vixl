# Windows installation, updates, and GitHub releases

[Documentation home](../README.md) · [Getting started](../getting-started.md) · [Visual gallery](../gallery.md)

Vixl is a headless design engine for AI agents; people can drive the same interfaces.

## Install once

1. Open [the latest GitHub release](https://github.com/jxburros/Vixl/releases/latest).
2. Download the file named **Vixl-Setup-VERSION-windows-x64.exe** and run it.
3. Run `vixl --version` and `vixl --help` from any directory. If `vixl` is not found, close every window of your terminal application and reopen it (restart VS Code too if you use its integrated terminal), or see [Using the current terminal](#using-the-current-terminal).

Python and the engine dependencies are bundled. The installer requires no administrator privileges. It installs to `%LOCALAPPDATA%\Programs\Vixl` and prepends its `bin` directory to your **user** PATH, preserving the other entries. That PATH entry is the primary mechanism, but processes that were already running keep their old environment.

So that existing terminals and AI agents (for example an agent spawned by a desktop app that was open during installation) can run `vixl` at once, the installer also copies the launcher to `%LOCALAPPDATA%\Microsoft\WindowsApps\vixl.exe`. Windows 10/11 puts that folder on the user PATH by default, so running processes already search it. The copy is made only when the folder exists and is on PATH, and never over another program's `vixl.exe`: an existing file there is replaced only if it is byte-identical to the launcher of the Vixl installation being upgraded. The uninstaller removes the copy only if it still matches the installed launcher. The copy is an `.exe` (not a `.cmd` shim) because Git Bash does not find commands by `.cmd` extension. It locates the installation through `VIXL_HOME` if set, then the installer's `HKCU\Software\Vixl\InstallRoot` record, then `%LOCALAPPDATA%\Programs\Vixl`. It supplies a Start menu shortcut and a normal Windows uninstaller. The shortcut runs `vixl start`, the [launcher page](interfaces.md#start-a-workspace-without-a-terminal) for choosing a workspace folder and starting it, in a minimized console window; an installation made by an older installer keeps its old shortcut (a bare `vixl`) until the installer runs again. Windows x64 is the current installer target; macOS/Linux users can continue using the Python package. WSL is a separate Linux environment, not the Windows installation.

The first installer is not Authenticode-signed: a Windows publisher/SmartScreen warning may appear. The repository currently has no signing certificate configured. Download from the official repository's Releases page. `SHA256SUMS.txt` is provided for artifact verification; checksums do not constitute an independent publisher signature.

### Using the current terminal

An installer cannot change the environment of its parent terminal or agent process. In most existing sessions `vixl` still works at once through the `WindowsApps` copy described above; `Get-Command vixl -All` (PowerShell) or `which -a vixl` (Git Bash) shows which copy runs. If `vixl` is still not found (for example because `WindowsApps` is not on that session's PATH), run `%LOCALAPPDATA%\Programs\Vixl\bin\vixl.exe` directly, or prepend only its launcher directory, preserving session-specific PATH entries:

```powershell
$VixlBin = Join-Path $env:LOCALAPPDATA 'Programs\Vixl\bin'
$env:Path = "$VixlBin;$env:Path"
Get-Command vixl -All
vixl --version
vixl updates status --json
```

For a custom install location, substitute its `bin` directory. To avoid any PATH ambiguity, use `& "$VixlBin\vixl.exe" --version` or `& "$VixlBin\vixl.exe" update`. In Command Prompt, use `set "PATH=%LOCALAPPDATA%\Programs\Vixl\bin;%PATH%"`. In Git Bash, use `export PATH="$(cygpath -u "$LOCALAPPDATA")/Programs/Vixl/bin:$PATH"`.

Check the version from the exact executable your agent invokes before using documented options. A pip install and the Windows managed install are separate: updating one does not update the other. Documentation on `main` may describe features newer than the latest published installer; use documentation at your installed release tag or install the matching published release. Grouped SVG vectors/plain outlined text require 0.11.1+, and shaped Unicode text plus `--svg-policy strict` require 0.12.0+.

Immediate explicit activation is available in 0.12.1+. When upgrading from an older updater, it may still report a staged update once; launch Vixl once to activate that release, or run the matching installer. New installers also put update/check/rollback controls in the stable launcher so recovery does not depend on importing a broken or older engine. Runtime updates do not replace that launcher.

### Recovering from an inaccessible pending update

Older launchers can crash in `probe` / `Path.is_file` with `[WinError 5] Access is denied` before they reject an inaccessible pending runtime. If `install.json` still names a working `current` version, bypass the pending switch and turn off automatic retries:

```powershell
$VixlExe = Join-Path $env:LOCALAPPDATA 'Programs\Vixl\bin\vixl.exe'
& $VixlExe updates off
& $VixlExe --version
```

This clears `pending` without deleting projects or installed runtimes. `previous: null` means rollback is unavailable; it does not prevent continuing with `current`. The fixed launcher rejects the inaccessible candidate, preserves the active runtime, and records the path and operating-system error under `last_error` in `vixl updates status`. Update settings work even when the active engine cannot start.

Access denied can come from file permissions or security software; the traceback alone does not identify which. Repair the installation using an installer containing this fix, and check Windows Security's Protection History if access remains blocked. Installing only an engine update does not replace an older launcher. After repair, use `vixl updates on` to re-enable automatic updates.

### Moving from the earlier pip installation

Install the new Windows edition first. After reopening the terminal, `where vixl` (Command Prompt) or `Get-Command vixl` (PowerShell) should resolve to `...\Programs\Vixl\bin\vixl.exe`.

Once that works, you may remove the older Python package with `python -m pip uninstall vixl-engine`, using the same Python that installed it. This does not remove the managed Windows installation, your `.vixl` projects, or your provider configuration. A system-level `vixl.exe` earlier in the system PATH may take precedence over the user PATH; remove that older installation or launch the managed executable by its full path.

The source ZIP in Downloads is not needed by the installer edition. Keep your own projects outside the application's `versions` and `update-work` folders. The uninstaller removes installed runtimes, update metadata and its own PATH entry; it does not remove projects elsewhere or `~/.config/vixl/providers.json`.

## Automatic updates

Automatic updates are enabled on a new installation. A normal `vixl` launch starts a detached background check at most once every 24 hours, including failed/offline checks. There is no scheduled task or always-running service. If Vixl is not launched, it does not check. Editing starts without waiting for the network, and the worker never writes to CLI JSON, binary image output, or MCP streams.

Only the latest **published stable** GitHub release with a compatible Windows update manifest is eligible. Drafts, prereleases, equal versions, and downgrades are ignored or rejected. The updater:

1. Gets release metadata from the fixed `jxburros/Vixl` GitHub repository over HTTPS.
2. Downloads the runtime ZIP and verifies its exact size and SHA-256 against the release manifest.
3. Rejects unsafe ZIP paths, links, case-colliding paths, NTFS alternate streams and oversized archives.
4. Extracts into a temporary directory and runs an offline rendering/API/MCP startup health check.
5. Moves the validated runtime into its own version directory.
6. For explicit `vixl update`, checks the installed path and atomically switches the active-version pointer before returning success. Background updates remain pending and activate after another health check on a subsequent normal launch.

The previous runtime remains on disk. Existing processes continue using their original runtime: an update never replaces loaded executables or DLLs. A failed candidate health check clears the pending switch and leaves the current working version active. Failed user commands, validation failures and editing errors do **not** trigger rollbacks. Runtime regressions not detectable by the startup check may require manual rollback.

Offline operation keeps working. `vixl updates status` exposes the last background failure; checks remain silent otherwise. `update --check` and `updates` commands do not activate an already pending version before inspecting/changing settings. Explicit `update` activates the verified release immediately, including an already staged copy.

## Controls

```text
vixl update --check       Check now; do not download an application update
vixl update               Download, verify, and activate now; report the active version
vixl updates status       Inspect installed versions, settings, and last check/error
vixl updates off          Disable background checks and cancel pending activation
vixl updates on           Re-enable future automatic checks
vixl update --rollback    Use the previous runtime on subsequent launches; disable auto-update
```

All commands support `--json`. Explicit `vixl update` is allowed even with automatic updates turned off. An open interactive shell continues running its original version after these commands; exit and relaunch to use the selected version.

For reproducible scripts, either turn updates off or set `VIXL_NO_UPDATE=1` for their environment. That suppresses automatic checks **and pending activation** for those launches. For example, in Command Prompt:

```bat
set "VIXL_NO_UPDATE=1"
vixl --version
```

Downloaded runtimes are retained for recovery and are not garbage-collected automatically. The stable launcher implements update protocol 1. A future incompatible launcher/protocol change will require running a newer installer instead of silently replacing an executable currently in use. Re-running the installer preserves the automatic-update preference and refuses downgrades.

Python installations intentionally do not self-update or invoke pip. They return an explanatory error for managed update commands; update them using your environment's package-management workflow.

## Maintaining releases

`.github/workflows/release.yml` builds and tests Windows installers on pull requests that change packaging (`distribution/`, `src/vixl/__init__.py`, the updater, `pyproject.toml` or the workflow itself), on version changes pushed to `main` and on version tags; the push and tag runs also run the full test suite on Linux and Windows before anything is published. Test artifacts can be downloaded from the successful Actions run. Normal CI (`test.yml`) tests Python 3.11–3.14 on Linux, macOS and Windows on every pull request, runs `ruff check`, the golden-image suite, MP4/WebM tests with ffmpeg in one Linux job, and two `pip-audit` jobs: the one over the runtime dependencies (the base install, no extras) fails the run on a known vulnerability, and the one over the extras and dev tools only reports. Every `uses:` in the workflows and in `action.yml` names a full 40-character commit SHA with the release in a comment (`# v7.0.1`); `scripts/check_workflow_pins.py`, run by the lint job, fails on a tag or branch reference. Dependabot proposes dependency (`pyproject.toml` with `uv.lock`) and GitHub Actions updates weekly, one grouped pull request each, SHA pins included. Its pull requests cannot advance the version, so `versions / validate` fails on them until someone pushes a version bump or combines them into a release. `mcp` 2.x is left out until Vixl is ported to it. To exercise the installer on a pull request that does not touch those paths, run the workflow manually (`workflow_dispatch`).

To publish a stable release:

1. Update the single-sourced version in `src/vixl/__init__.py` (package, API and bundle versions derive from it, including the pins inside the `.mcpb` and the Claude Code bundle), then the places that repeat it: `.claude-plugin/plugin.json`, the release line in `README.md` and the documentation home, both `ARG VERSION=` lines in `distribution/container/Dockerfile` (the `ghcr.io/jxburros/vixl:X.Y.Z` image tag, checked by `tests/test_container.py`), the tag in step 3 and the sample manifest in [file format](file-format.md). Then run `python scripts/published_pins.py --latest`: the commands people copy (the `uvx` and `pip` pins in `README.md` and `getting-started.md`, the action pin in [CI](../guides/automation/ci.md)) and the repository's `.mcp.json` follow `distribution/published.json`, the newest version on PyPI, never the source version, so they work in the days before a version is published. The `install-pins` job of `release-validation.yml` fails when that version is not on PyPI or has no tag. Update release notes (see [release notes](#release-notes)) and documentation as needed. Record the version's quality scores with `python -m evals.release_quality --record` and commit `evals/quality-history.json`; it prints the comparison with the previous release, and the tests fail without the entry (see [quality per release](../../evals/README.md#quality-per-release)).
2. Run tests and review the PR's **Windows installer and releases** workflow. It runs a real silent installer, verifies PATH lookup, creates/exports a project using the frozen runtime, activates an explicit update before any normal launch with mocked network transport, checks corrupted-candidate recovery, and uninstalls while preserving a user project and existing PATH entries.
3. Tag the reviewed commit with its exact version and push the tag:

   ```bash
   git tag v0.40.0 <reviewed-commit>
   git push origin v0.40.0
   ```

4. The tag workflow re-runs tests, checks tag/package-version consistency and builds the distributions. The publish job then waits in the protected `release` environment until a required reviewer approves the deployment (Actions run, **Review deployments**). Approve only a run whose commit and version you reviewed. After approval it creates a **draft** GitHub release. It uploads every artifact before publishing it as the latest stable release. No release becomes visible to the updater while files are still being uploaded.

The workflow's top-level permission is `contents: read`. Only the publish job, inside the `release` environment, gets GitHub's built-in token with `contents: write` and `actions: write`; the latter starts Python publication after a release from main. A `plan` job with read-only permissions first checks whether the version is already published, so a push to main that only edits `CHANGELOG.md` skips the publish job instead of asking for an approval. No personal token is required. If publication fails after draft creation, inspect that draft and the workflow logs; do not mutate assets of an already published version. Publish a new version for fixes. Release tags and assets are treated as immutable by convention.

### Vixl host for AI Server Studio

The installer's optional task **Run Vixl host for AI Server Studio** (off by default) registers a per-user Scheduled
Task named `Vixl host`, so it needs no administrator rights: it starts at logon, restarts a minute after a failure and
runs `vixl host --root %LOCALAPPDATA%\Vixl\host --offline --bind 127.0.0.1 --port 8767 --token-file
%LOCALAPPDATA%\Vixl\host-token`. The installer (`distribution/windows/host-task.ps1`, run from its `[Code]`)
generates a 32-byte random token, writes it to `host-token` and writes `%LOCALAPPDATA%\Vixl\host.json`:

```json
{"url": "http://127.0.0.1:8767", "token_file": "C:\\Users\\you\\AppData\\Local\\Vixl\\host-token"}
```

Both files are readable by the installing user only (inheritance removed, one access rule for the user's SID). After
the updater activates a version (`vixl update`, `vixl update --rollback`, a pending update activated on a later
launch, or an installer upgrade) it restarts the task with `schtasks /End` and `/Run` when `host.json` exists, so the
host serves the new runtime; a failed restart never fails the update. The host task's own launch does not restart
itself. The uninstaller stops and removes the task and deletes `host.json` and `host-token`; the workspaces under
`%LOCALAPPDATA%\Vixl\host` stay.

Not built: a machine-wide Windows service (`sc.exe` or NSSM), which needs an elevated installer and would write
`%ProgramData%\Vixl\host.json`. Which of the two AI Server Studio's detection expects is not confirmed yet.

Manual checklist, on a clean Windows account without administrator rights (`distribution/test_windows_install.ps1`
runs the automated part with `VIXL_TEST_HOST_TASK=1`):

1. Install with the task ticked: no UAC prompt.
2. `host.json` and `host-token` exist; `icacls` lists only your account on each.
3. Task Scheduler shows `Vixl host` (at logon, restart on failure, your account) running; `GET /host/health` with
   the token answers `{"ok": true}`, without it `401`.
4. Sign out and in: the task runs again. End `vixl-engine.exe`: it restarts within a minute.
5. `vixl update` to a newer release: `GET /host/info` reports the new version.
6. Uninstall: the task, `host.json` and `host-token` are gone and `%LOCALAPPDATA%\Vixl\host` remains.

### Container image

`distribution/container/Dockerfile` builds the official `vixl host` image from the published PyPI release:
`ghcr.io/jxburros/vixl:X.Y.Z` (python-slim, `vixl-engine[server,pdf]`) and `ghcr.io/jxburros/vixl:X.Y.Z-full`
(the same with ffmpeg, `--target full`). It runs as uid 10001 with `ENTRYPOINT vixl host --root /data --offline
--bind 0.0.0.0` on port 8767, keeps workspaces in the `/data` volume and caches under `HOME=/tmp/vixl`, so it runs
with `--read-only --tmpfs /tmp`. The token comes from `VIXL_HOST_TOKEN` or a file named by `VIXL_HOST_TOKEN_FILE` (a
mounted secret); the `HEALTHCHECK` reads it the same way, since `/host/health` needs the token. Because the host is
offline, the build fetches every content pack in `vixl.packs.PACKS` into `VIXL_PACK_DIR=/opt/vixl/packs`, each checked
against its pinned SHA-256. Running it is covered in [run Vixl as a service](../guides/automation/run-as-a-service.md).

```bash
docker run -d --read-only --tmpfs /tmp -v vixl-data:/data -p 127.0.0.1:8767:8767 \
  -e VIXL_HOST_TOKEN="$VIXL_HOST_TOKEN" ghcr.io/jxburros/vixl:0.40.0
```

`.github/workflows/container.yml` builds both tags on a `v*` tag push (also `workflow_dispatch` with a version, and
`workflow_call`), waits for the version on PyPI, smoke-tests each image read-only (`/host/info` with the token, a
document, `compose`, a PNG export job and its download, the health status, uid 10001, ffmpeg in `-full`) and pushes
it with the built-in token (`packages: write`). It uses the runner's docker CLI rather than docker actions, so every
`uses:` stays SHA-pinned. A tag the release workflow creates with the built-in token does not start other workflows,
so after such a release run the container workflow manually (or call it from the release workflow).

### Repository setup (owner, once)

The workflow expects these settings; it cannot create them. Until the environment has a required reviewer, GitHub
creates it on first use without protection and the publish job runs unapproved.

1. **Settings → Environments → New environment**, named `release`.
2. Under **Deployment protection rules**, turn on **Required reviewers** and add the maintainers who may approve a
   release. Turn on **Prevent self-review** when more than one maintainer can approve.
3. Under **Deployment branches and tags**, choose **Selected branches and tags** and add the branch `main` and the
   tag pattern `v*`.
4. The PyPI environment `pypi` (see [Python and agent bundles](#python-and-agent-bundles)) can carry the same
   reviewer rule; a release from main already passed the `release` approval before it starts `pypi.yml`.

Release assets:

- `Vixl-Setup-VERSION-windows-x64.exe` — installer for people.
- `vixl-VERSION-windows-x64.zip` — complete runtime used by the updater.
- `vixl-update.json` — protocol/platform/version, asset filename, SHA-256 and byte size.
- `SHA256SUMS.txt` — checksums of every release asset (the publish job rewrites it to cover the Windows files, the wheel, the source distribution, the `.mcpb` and the plugin ZIP).
- Python wheel and source distribution — optional pip/developer installs.
- `vixl-catalog.json` and `vixl-catalog.schema.json` — the design catalog bundle for host applications (`vixl catalog export`) and its JSON Schema.
- `vixl-host-api.schema.json` — the `vixl host` API contract (`vixl host --schema`): every endpoint's request and response, with `host_api`.

An update trusts HTTPS and access control of the official GitHub repository. The manifest and artifact have the same trust root; checksums detect corruption or mismatched downloads but do not defend against compromise of the repository's release permissions. A signed manifest ([#756](https://github.com/jxburros/Vixl/issues/756)) and Authenticode signing are future hardening options.

### Release notes

Each release gets a `CHANGELOG.md` section, written as an edit pass over the entries collected under Unreleased:

- A section that marks anything "(breaking)" opens with `### Upgrading from X.Y`: one bullet per breaking change, saying what to do (the command, field or flag that restores or replaces the old behaviour).
- Entries describe behaviour for users. No internal plan IDs (craft plan steps, eval brief numbers such as `T08`); link a planning page once at most. Issue numbers (`#213`) are fine.
- Remove claims that later entries contradict before tagging.

`tests/test_docs_coverage.py` checks the first two rules on released sections.

### Dependencies

- `mcp` is accepted from 1.21.1 up to 3 (`src/vixl/sdk_compat.py` covers both lines). The `minimum-versions` CI job
  also installs the newest 1.x and 2.0.0, which the lowest and highest resolutions skip.
- `pydantic` is declared (`>=2.11,<3`): the MCP modules import it directly. The floor is what `mcp>=1.21.1` itself
  requires (2.12 on Python 3.14); the `minimum-versions` CI job installs the lowest declared versions to keep every
  floor true.
- `shapely` stays a required dependency. Vector boolean operations, path splitting, outline strokes and scatter are
  part of the create/apply loop, and an optional extra would turn them into `missing_dependency` errors. It is
  imported inside the functions that use it, so start-up and plain rendering do not load it;
  `tests/test_dependencies.py` keeps it that way.
- The wheel stays under 8 MB (a CI step fails above that) and the source distribution under 15 MB. The sdist carries
  `tests/`, `docs/`, `skills/` and `CHANGELOG.md`, because tests read them; media and showcases live in VixlExamples.
- `uv.lock` pins the development environment (`uv sync --extra dev`). The `locked` CI job runs the tests from it,
  the lint job fails when it no longer matches `pyproject.toml` (`uv lock --check`; run `uv lock` after changing a
  dependency), and Dependabot proposes updates. The test matrix still installs fresh resolutions, so the published
  ranges stay tested. Render reproducibility for documents is a separate question.

### Release rhythm and soak

- Pull requests stay near 800 changed lines and soak before merging (see CONTRIBUTING.md, "Change size and release
  rhythm"). `pr-size.yml` warns about size; `pr-hygiene.yml` warns about authorship trailers. Both are advisory.
- Cut releases on a steady cadence, weekly at most while the surface is moving, rather than after a large pile of
  unreleased changes.
- Before a stable tag, let a candidate soak for at least 48 hours: build the distributions and the `.mcpb` from the
  candidate commit, install them and run the packaging tests and `test_native_*` scripts against the installed
  bundle. A release candidate may be published to TestPyPI first.
- A breaking release opens with `### Upgrading from X.Y` (see [release notes](#release-notes)).
- Open maintainer decisions: requiring approval through a GitHub Environment for `release.yml`, branch protection
  with a required review, and CODEOWNERS for `fetch.py`, `interfaces.py`, `updater*`, `distribution/` and `.github/`.

## Python and agent bundles

`.github/workflows/pypi.yml` builds and tests wheels/source distributions and agent bundles.
Tagged releases publish `vixl-engine` using PyPI Trusted Publishing. Before the first release,
configure a PyPI pending/trusted publisher with owner `jxburros`, repository `Vixl`, workflow
`pypi.yml`, and environment `pypi`; create that GitHub environment with the desired protections.
No PyPI password belongs in the repository. A manual workflow run on a branch only builds
artifacts; a manual run on a version tag also publishes. A version tag must match
`src/vixl/__init__.py`; use a new version for a new release.
Publication is an external release step, not something a source checkout can guarantee.
The source distribution explicitly includes `src/vixl` (including bundled runtime data),
`pyproject.toml`, `README.md` and `LICENSE`, plus Hatch's automatic metadata.
Keep repository artwork, explorations and
other development assets out of it so each Python distribution stays below PyPI's
100 MB per-file limit.

Install from PyPI (PyPI carries 0.24.1 and later):

```bash
uvx --from vixl-engine vixl mcp --workspace .
pip install 'vixl-engine[server,pdf]'
```

MCP is included in the base package (there is no `mcp` extra). The optional extras are `server` (REST and live review), `pdf` (PDF page import), `re2` (linear-time matching of callers' regular expressions on a shared server, see [interfaces](interfaces.md#regular-expressions-from-callers)), `anthropic` (the Anthropic provider) and `dev` (tests and tooling).

Build the Claude packages with `python distribution/package_extensions.py`. The release workflow
attaches `vixl.mcpb` and `vixl-claude-code.zip` alongside Python and Windows artifacts. Both include
the skill and all its reference files. Both require [uv](https://docs.astral.sh/uv/getting-started/installation/).
Both bundles start `uvx --from vixl-engine==VERSION`, the exact PyPI release. PyPI never lets a published
version be replaced, so the pin cannot be pointed at other code later the way a tag archive can. That version
must be on PyPI before the bundles work; the release workflow starts PyPI publication right after the GitHub
release. Where PyPI is unavailable, pin a commit instead: `uvx --from git+https://github.com/jxburros/Vixl@<commit-sha> vixl mcp`.
Open the `.mcpb` in Claude Desktop and select the workspace folder. Desktop loads the MCP server
instructions; the included skill files are reference material, not an automatically installed Desktop skill.

For Claude Code, this repository is also a plugin marketplace:

```text
/plugin marketplace add jxburros/Vixl
/plugin install vixl@vixl
```

For local development, `claude --plugin-dir /absolute/path/to/Vixl` loads the same skill and MCP
configuration. The server operates in the client's current directory. The `.mcp.json` config uses
the pinned PyPI version; when testing unpublished code, replace `vixl-engine==VERSION` with
`--from /absolute/path/to/Vixl` in a local copy of the config.


### The `vixl` alias on PyPI

The package is `vixl-engine`, while the command and the import are `vixl`, so `pip install vixl` is the first thing
people and agents try, and it finds nothing. `python distribution/alias_package.py --out build/alias` writes a
meta-package named `vixl` that contains no code and depends on `vixl-engine` at exactly its own version (the `pdf`,
`server` and `anthropic` extras pass through). The release workflow builds it beside the main package and uploads
it as the `alias-package` artifact; the `alias` job of `pypi.yml` publishes it after `vixl-engine`.

That job is off until the owner has done two things, once:

1. On PyPI, add a pending trusted publisher for the project name `vixl` with the same owner, repository, workflow
   and environment as `vixl-engine` (above). This claims the name. If PyPI refuses the name, stop here: the docs
   keep saying `pip install vixl-engine`.
2. In the repository, set the Actions variable `PYPI_ALIAS_PUBLISH` to `true`.

Both the build step and the publish job continue on error and nothing waits for them, so a problem with the alias
cannot hold up a release. The job has not run yet; check its first run in a `dry_run` release.

### MCP registry

`python distribution/mcp_registry.py` prints the `server.json` that lists Vixl in the
[official MCP registry](https://registry.modelcontextprotocol.io) as `io.github.jxburros/vixl`: the PyPI package
`vixl-engine` at the release version, started with `uvx` and the arguments `mcp --workspace DIR`. It is generated
from the single-sourced version, like the `.mcpb` manifest, so there is no checked-in copy to bump.
`tests/test_install_docs.py` validates it against the registry's JSON schema.

The registry accepts the entry only when two things are true of the published package:

- its README carries the line `mcp-name: io.github.jxburros/vixl` (a comment at the end of `README.md`), which proves
  the package belongs to the server name;
- `uvx vixl-engine==VERSION mcp --workspace DIR` starts the server, which needs the `vixl-engine` console script.

Both arrive with the first release after 0.35.0, so that is the first version that can be listed.

The `mcp-registry` job of `release.yml` publishes the entry after the PyPI job, signing in with GitHub OIDC (which
may publish under `io.github.jxburros/`). It is off until the owner sets three Actions variables:

- `MCP_REGISTRY_PUBLISH`: `true`.
- `MCP_PUBLISHER_URL`: the Linux x86-64 archive of one tagged `mcp-publisher` release, a URL under
  `https://github.com/modelcontextprotocol/registry/releases/download/v`.
- `MCP_PUBLISHER_SHA256`: that archive's SHA-256. The job refuses any other URL and a checksum mismatch, so the
  release workflow never runs an unpinned binary.

Nothing depends on the job and it continues on error. It has not run yet. To publish by hand instead, write the
file with `python distribution/mcp_registry.py --out server.json`, then run `mcp-publisher login github` and
`mcp-publisher publish` in that folder.

Directory listings are separate, manual steps for the owner: submitting `vixl.mcpb` to the Claude extension
directory and adding Vixl to other MCP directories. The per-client commands they need are the table under
[Install for your agent](../../README.md#install-for-your-agent), which `tests/test_install_docs.py` checks.

### macOS and Linux

There is no macOS installer and no Homebrew formula yet. The supported route is the Python package as a
command-line tool, in its own environment:

```text
uv tool install vixl-engine        # or: pipx install vixl-engine
uv tool upgrade vixl-engine        # or: pipx upgrade vixl-engine
```

Updates are the installing tool's: `vixl update` and automatic updates belong to the Windows installer only.
A Homebrew tap (`brew install jxburros/vixl/vixl`) needs a tap repository and a macOS runner to prove the formula,
and a signed, notarised `.pkg` needs an Apple Developer ID; both wait on the owner.


## Verified version changes on main

A version change in `src/vixl/__init__.py`, with a matching changelog section, can be merged
through a tested pull request. The release workflow runs on main and builds the same Linux
Python distributions, MCP/Claude extensions, Windows runtime, launcher, and installer as a
tagged release. It creates the version tag at the tested main commit, uploads every asset to
a draft, then publishes. An already published version is skipped; a failed draft upload can
be resumed. Tag-triggered releases remain supported, and tag/package version agreement is
checked. Publishing requires successful Linux tests, Windows tests, and installation checks.

After publishing a new GitHub release from main, the workflow explicitly starts
`pypi.yml` on the released tag. GitHub does not trigger tag-push workflows for tags
created using `GITHUB_TOKEN`; `workflow_dispatch` provides the handoff. Python
publication remains in its existing `pypi` environment with Trusted Publishing.
Tag pushes by maintainers continue to trigger Python publication directly.

If the handoff fails after GitHub publication, or an older release is missing from
PyPI, start the Python workflow on that existing tag:

```bash
gh workflow run pypi.yml --repo jxburros/Vixl --ref v0.17.0
```

Check the **Publish Python and agent bundles** run and the package version on PyPI
before considering the release complete. Already published GitHub releases are
skipped without another handoff. Python publication runs for the same ref are
serialized, and the updated Python workflow skips existing distribution files on
retry rather than trying to replace them. Older tags use the workflow saved at
that tag, so inspect an older run before retrying a partially published version.
