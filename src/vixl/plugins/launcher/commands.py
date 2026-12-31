"""``vixl start`` through the ``cli-command`` hook: the launcher page, or ``--shortcut`` to make it clickable."""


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
