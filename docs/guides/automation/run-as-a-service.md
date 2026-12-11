# Run Vixl as a service

[Documentation home](../../README.md) · [Guides](../README.md) · [Hosting reference](../../reference/interfaces.md#hosting-vixl) · [Security policy](../../../SECURITY.md)

`vixl host` is Vixl as one long-running process: many workspaces, one bearer token, REST. Your application holds
the token and keeps its own users apart by workspace. The container image is that command with safe defaults
baked in. This page is the short version; every route, error and limit is in the
[hosting reference](../../reference/interfaces.md#hosting-vixl).

## What the image contains

`distribution/container/Dockerfile` builds it from the published PyPI release:

- Python 3.12 (Debian slim) with `vixl-engine[server,pdf]`, running as uid 10001, never root.
- The content packs, fetched and checksum-verified at build time, because the service runs offline
  (`VIXL_OFFLINE=1`): no URL imports, no font or pack downloads, no AI providers.
- The entrypoint `vixl host --root /data --offline --bind 0.0.0.0` on port 8767, and a health check.
- Nothing writable outside `/data` and `/tmp`. The `-full` variant adds ffmpeg for MP4 and WebM exports.

## Run it

<!-- docs-test: skip starts a container; Docker is not part of the docs test -->
```bash
export VIXL_HOST_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker run -d --name vixl --read-only --tmpfs /tmp -v vixl-data:/data -p 127.0.0.1:8767:8767 \
  -e VIXL_HOST_TOKEN ghcr.io/jxburros/vixl:VERSION
```

`VERSION` is a release number (`vixl --version` prints the one you have). If the registry has no image for that
release, build the same thing from a checkout of the repository:

<!-- docs-test: skip builds a container image; Docker is not part of the docs test -->
```bash
docker build -f distribution/container/Dockerfile --build-arg VERSION=X.Y.Z -t vixl:X.Y.Z .
```

Without Docker it is the same command on any machine with Python:

```bash
python -m pip install 'vixl-engine[server]'
vixl host --root ./host-data --offline
```

## The four settings that matter

| Setting | How | Notes |
| --- | --- | --- |
| Workspace volume | `-v vixl-data:/data` (`--root DIR`) | One folder per workspace, created on first use. Documents are saved after every call, so this volume is your state: back it up. A bind mount must be writable by uid 10001. |
| Token | `-e VIXL_HOST_TOKEN`, or `VIXL_HOST_TOKEN_FILE=/run/secrets/…` for a mounted secret | Required: the host refuses to start without one, and refuses one under 24 characters. Every request needs it, on loopback too. Twenty wrong tokens from one address in a minute get `429`. |
| Limits | flags after the image name, or the environment variables | See below. |
| TLS | a reverse proxy in front, or `--tls-cert` and `--tls-key` | The token travels in a header. Plain HTTP beyond loopback prints a warning for a reason. |

Because the entrypoint binds to an address other machines can reach, the limits start switched on:

| Flag | Environment | Default | Bounds |
| --- | --- | --- | --- |
| `--max-concurrent N` | `VIXL_MAX_CONCURRENT` | CPU count, at least 2 | Heavy calls at once per workspace: operations, checks, previews, exports, uploads. One over the cap gets `429` with `Retry-After`. |
| `--call-timeout S` | `VIXL_CALL_TIMEOUT` | 120 | Seconds a call runs inline. After that it answers `202` with a job to poll; the work goes on. |
| `--call-hard-timeout S` | `VIXL_CALL_HARD_TIMEOUT` | 600 | Seconds after which a running call is cancelled. |
| `--max-megapixels N` | `VIXL_MAX_MEGAPIXELS` | 40 | Pixels one call may render; also caps canvases and imports. |
| `--max-pages N` | `VIXL_MAX_PAGES` | 200 | Pages one export may write. |
| `--job-ttl S` | | 3600 | Seconds an export stays downloadable. |

Request bodies are capped too: 1 MiB of JSON, 64 MiB for an upload. `--no-call-limits` drops the defaults; on a
shared service, don't. `GET /host/info` reports the limits the process is running with and where each came from
([per-call limits](../../reference/interfaces.md#per-call-limits)).

A small shared box might run:

<!-- docs-test: skip starts a container; Docker is not part of the docs test -->
```bash
docker run -d --read-only --tmpfs /tmp -v vixl-data:/data -p 127.0.0.1:8767:8767 -e VIXL_HOST_TOKEN \
  ghcr.io/jxburros/vixl:VERSION --max-concurrent 2 --call-timeout 60 --max-megapixels 25
```

## Health check

`/host/health` needs the token like every other route:

```bash
curl -fsS -H "Authorization: Bearer $VIXL_HOST_TOKEN" http://127.0.0.1:8767/host/health
```

It answers `{"ok": true, "warm": false}`; `warm` turns true once a workspace has been used. Without the token it
answers `401`. The image's own `HEALTHCHECK` makes the same request every 30 seconds, reading the token the way the
host does, so `docker ps` and an orchestrator see `healthy` without extra setup.

## Connect a client

**REST.** Send the token on every request. Routes under `/w/{workspace}/` act in that workspace's folder; a
workspace name is 1 to 64 characters of `a-z`, `0-9`, `-` and `_`.

```bash
curl -s -H "Authorization: Bearer $VIXL_HOST_TOKEN" -H 'Content-Type: application/json' \
  -X POST http://127.0.0.1:8767/w/acme/documents -d '{"name": "poster", "size": "instagram-post"}'
```

The answer carries the document's `id` (`d_` and eight hex digits) and `revision`. From there: `POST
…/documents/{id}/operations` to edit, `…/check` to check, `…/preview` for a PNG, and `…/exports` for a file, which
always runs as a job you poll and download. `vixl host --schema` prints the whole contract as JSON Schema, and
`GET /catalog/tools?profile=studio` is a ready-made tool list for your own model
([routes](../../reference/interfaces.md#hosting-vixl)).

**MCP.** The host does not speak MCP. An agent that should use Vixl directly gets its own server, one workspace
per process: `vixl mcp --workspace DIR --http` serves Streamable HTTP at `/mcp` on port 8766 and takes the same
limit flags. It reads its token from `VIXL_API_TOKEN`, and needs one before it will bind beyond loopback
([Streamable HTTP](../../reference/interfaces.md#streamable-http-and-live-review)). The same image can run it by
replacing the entrypoint; turn the image's health check off, since it asks the host port:

<!-- docs-test: skip starts a container; Docker is not part of the docs test -->
```bash
docker run -d --read-only --tmpfs /tmp -v agent-data:/data -p 127.0.0.1:8766:8766 -e VIXL_API_TOKEN \
  --no-healthcheck --entrypoint vixl ghcr.io/jxburros/vixl:VERSION \
  mcp --workspace /data --http --host 0.0.0.0 --port 8766 --offline
```

The client connects to `http://127.0.0.1:8766/mcp` with the header `Authorization: Bearer` and the token.

## What not to expose

- **The port, to the internet.** Publish it on loopback or a private network (`-p 127.0.0.1:8767:8767`) and let
  your application or a TLS proxy be the only caller.
- **The token, to end users or a browser.** It is one token for every workspace. Whoever holds it can read and
  change all of them; the host has no per-user accounts and no origin check. Your application authenticates
  people and chooses the workspace.
- **The data volume, to other containers.** It holds every document, upload and export.
- **Outbound network, unless you mean it.** Leave `--offline` on. With it off, URL imports and font downloads make
  requests from inside your network.
- **Third-party plugins.** A service does not enable them, and operations sent to it cannot name file paths or
  linked files. Keep it that way rather than mounting extra folders to work around it.

Report a vulnerability through the [security policy](../../../SECURITY.md), not a public issue.
