"""``vixl start`` through the ``cli-command`` hook: the launcher page, or ``--shortcut`` to make it clickable.
``opened`` (the ``cli-open`` hook) mends the Start menu entry of an early Windows installer."""


def command(cmd, args, options, limits):
    if cmd != "start":
        return None
    from pathlib import Path

    from ...commands import Parser
    from ...errors import require
    from .server import MCP_PORT, Launcher, running_instance, serve, state_dir

    p = Parser(prog="vixl start", description="Open the Vixl launcher: a local page where you choose the workspace "
               "folder with your system's folder dialog, look at its designs, connect agent apps on this machine "
               "and update Vixl. No terminal is needed once a shortcut exists (the Windows installer adds one; --shortcut adds one elsewhere)")
    p.add_argument("--workspace", metavar="DIR", help="Start this folder at once instead of waiting for a choice")
    p.add_argument("--port", type=int, default=MCP_PORT, help="First port to try for the workspace's MCP server "
                   f"(default {MCP_PORT}; the next free one of ten is used)")
    p.add_argument("--no-browser", dest="browser", action="store_false", help="Print the page address instead of "
                   "opening it")
    p.add_argument("--shortcut", action="store_true", help="Add Vixl to the applications menu (Linux), "
                   "~/Applications (macOS) or the Start menu (Windows), then exit")
    a = p.parse_args(args)
    if a.shortcut:
        from .shortcut import install

        return install()
    require(0 < a.port < 65536, "--port must be between 1 and 65535", "usage_error", field="port")
    directory = state_dir()
    already = None if a.workspace else running_instance(directory)
    if already:
        if a.browser:
            import webbrowser

            webbrowser.open(already)
        return {"launcher": "already running", "url": already}
    launcher = Launcher(limits=limits, port=a.port, directory=directory)
    workspace = str(Path(a.workspace).expanduser().resolve()) if a.workspace else None
    if workspace:
        launcher.check(workspace)  # Refuse a missing or too-broad folder before anything listens.
    serve(launcher, workspace=workspace, browser=a.browser)
    return {"launcher": "stopped"}


def opened(options, limits):
    """Vixl run without a command. Installers before 0.38 made a Start menu entry that does this, and updates replace
    the runtime but not that entry, so clicking Vixl opened a command prompt and no page. Mend the entry and open the
    page this once; from then on ``vixl`` alone is only ever typed, and answers with the prompt."""
    import sys

    from ...errors import VixlError
    from .shortcut import install, outdated

    if not outdated():
        return None
    try:
        install()
    except (VixlError, OSError):
        return None  # The prompt names ``start``, which opens the page.
    print("Opening the Vixl page. To get the prompt instead, run vixl again in a terminal.", file=sys.stderr)
    return command("start", [], options, limits)
