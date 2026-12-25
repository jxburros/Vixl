"""Launcher: start a workspace from a window, with the operating system's folder dialog, instead of a terminal."""

PLUGIN = {
    "name": "launcher",
    "title": "Workspace launcher",
    "summary": "vixl start: a local page that picks the workspace folder with the system folder dialog, starts and "
               "stops its MCP server and shows the address to give an agent; --shortcut adds a clickable launcher.",
    "kind": "interface",
    "modules": ["commands", "picker", "server", "shortcut"],
    "hooks": {"cli-command": ["commands:command"]},
}
