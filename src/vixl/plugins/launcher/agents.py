"""Set up agent apps on this machine to use Vixl: read and write the ``vixl`` entry of their MCP settings.

The entry starts Vixl itself (stdio) for one workspace folder, so the app works without the launcher running. Only
that entry changes; the file as it was is kept beside it as ``NAME.vixl-backup``. A settings file Vixl cannot
rewrite faithfully (comments in JSON, an unusual TOML layout) is refused and left alone.
"""

import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import tomllib

ENTRY = "vixl"
# What the entry says about how to reach the server; anything else in it (env, timeouts) belongs to the person.
CONNECTION = {"type", "command", "args", "url", "headers", "http_headers", "bearer_token_env_var"}


def apps(*, platform=None, environ=None, home=None):
    """The supported apps: where each keeps its MCP settings and whether it seems to be installed."""
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    home = Path(home or Path.home())
    if platform == "win32":
        roaming = Path(environ.get("APPDATA") or home / "AppData" / "Roaming")
        local = Path(environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
        # The packaged (MSIX) Claude Desktop sees its own copy of the roaming folder.
        packaged = sorted((local / "Packages").glob("Claude_*/LocalCache/Roaming/Claude"))
        claude, code = packaged[0] if packaged else roaming / "Claude", roaming / "Code"
    elif platform == "darwin":
        support = home / "Library" / "Application Support"
        claude, code = support / "Claude", support / "Code"
    else:
        config = Path(environ.get("XDG_CONFIG_HOME") or home / ".config")
        claude, code = config / "Claude", config / "Code"
    claude_code = Path(environ["CLAUDE_CONFIG_DIR"]) if environ.get("CLAUDE_CONFIG_DIR") else home
    codex = Path(environ.get("CODEX_HOME") or home / ".codex")
    stdio = {"type": "stdio"}
    found = [
        ("claude-desktop", "Claude Desktop", claude / "claude_desktop_config.json", "mcpServers", {}, [claude]),
        ("claude-code", "Claude Code", claude_code / ".claude.json", "mcpServers", stdio,
         [claude_code / ".claude.json", home / ".claude"]),
        ("cursor", "Cursor", home / ".cursor" / "mcp.json", "mcpServers", {}, [home / ".cursor"]),
        ("vscode", "VS Code", code / "User" / "mcp.json", "servers", stdio, [code]),
        ("codex", "Codex", codex / "config.toml", "mcp_servers", {}, [codex]),
    ]
    return [{"id": ident, "title": title, "file": file, "key": key, "extra": extra,
             "found": any(marker.exists() for marker in markers)}
            for ident, title, file, key, extra, markers in found]


def _refuse(app, why):
    from ...errors import VixlError

    return VixlError("unsupported", f"{app['title']}'s settings file {why}, so Vixl left it unchanged. Add the entry "
                     f"yourself with the text under \"Set up another app\": {app['file']}")


def _read(app):
    """The settings text and its data; ``("", {})`` when there is no file yet."""
    try:
        text = app["file"].read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return "", {}
    except UnicodeDecodeError:
        raise _refuse(app, "is not plain text") from None
    if not text.strip():
        return text, {}
    try:
        data = tomllib.loads(text) if app["file"].suffix == ".toml" else json.loads(text)
    except ValueError:
        raise _refuse(app, "has comments or a mistake in it") from None
    if not isinstance(data, dict) or not isinstance(data.get(app["key"], {}), dict):
        raise _refuse(app, "is not laid out as expected")
    return text, data


def _workspace(entry):
    args = entry.get("args")
    if isinstance(args, list) and "--workspace" in args[:-1]:
        return str(args[args.index("--workspace") + 1])
    return None


def describe(app, wanted):
    """One app for the page. ``status``: ``ready`` (set up for ``wanted``), ``other`` (a different entry exists),
    ``none``, ``unreadable`` or ``missing`` (the app was not found)."""
    from ...errors import VixlError

    result = {"id": app["id"], "title": app["title"], "file": str(app["file"]), "workspace": None}
    if not app["found"]:
        return {**result, "status": "missing"}
    try:
        entry = _read(app)[1].get(app["key"], {}).get(ENTRY)
    except (VixlError, OSError) as exc:
        return {**result, "status": "unreadable", "message": str(exc)}
    if not isinstance(entry, dict):
        return {**result, "status": "none"}
    same = wanted is not None and all(entry.get(key) == wanted[key] for key in ("command", "args"))
    return {**result, "status": "ready" if same else "other", "workspace": _workspace(entry)}


def _write(path, text):
    """Replace ``path`` in one step after copying it to ``NAME.vixl-backup``, keeping its permissions. A settings
    file that is a link (dotfiles) stays one: the file it points to is replaced."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    if exists:
        shutil.copy2(path, path.with_name(path.name + ".vixl-backup"))
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        if exists:
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _toml_value(value):
    # A JSON string, number, boolean or list of them is also valid TOML, as long as the text is not \u-escaped.
    return json.dumps(value, ensure_ascii=False, default=str)


def _toml(app, text, data, entry):
    """``text`` with the ``[mcp_servers.vixl]`` table set to ``entry`` or, for None, removed. The standard library
    only reads TOML, so the edit is made on the lines and then read back: any difference beyond the entry is refused."""
    name = rf"""\s*{re.escape(app["key"])}\s*\.\s*(?:{ENTRY}|"{ENTRY}"|'{ENTRY}')\s*"""
    # Subtables such as [mcp_servers.vixl.env] stay when the entry is updated and go when it is removed.
    ours = re.compile(rf"\s*\[{name}\]" if entry is not None else rf"\s*\[{name}[\].]")
    kept, skipping = [], False
    for line in text.splitlines():
        if ours.match(line):
            skipping = True
        elif skipping and re.match(r"\s*\[", line):
            skipping = False
        if not skipping:
            kept.append(line)
    result = "\n".join(kept).rstrip("\n")
    if entry is not None:
        values = [f"{key} = {_toml_value(value)}" for key, value in entry.items() if not isinstance(value, dict)]
        result += ("\n\n" if result else "") + "\n".join([f"[{app['key']}.{ENTRY}]", *values])
    result += "\n" if result else ""
    try:
        faithful = tomllib.loads(result) == data
    except ValueError:
        faithful = False
    if not faithful:
        raise _refuse(app, "is laid out in a way Vixl cannot edit safely")
    return result


def change(app, wanted):
    """Set the app's ``vixl`` entry to ``wanted`` (``{command, args}``), or remove it for None."""
    from ...errors import require

    require(app["found"], f"{app['title']} was not found on this computer", "not_found", field="app")
    text, data = _read(app)
    servers = dict(data.get(app["key"], {}))
    entry = None
    if wanted is None:
        if ENTRY not in servers:
            return
        del servers[ENTRY]
    else:
        old = servers.get(ENTRY)
        own = {key: value for key, value in old.items() if key not in CONNECTION} if isinstance(old, dict) else {}
        entry = servers[ENTRY] = {**app["extra"], **wanted, **own}
    toml = app["file"].suffix == ".toml"
    # An emptied table disappears from a TOML file; in JSON the empty object stays.
    data = {**data, app["key"]: servers} if servers or not toml else {k: v for k, v in data.items() if k != app["key"]}
    _write(app["file"], _toml(app, text, data, entry) if toml
           else json.dumps(data, indent=2, ensure_ascii=False) + "\n")
