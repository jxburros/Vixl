"""Launcher: open a workspace, look at its designs, connect agent apps and keep Vixl up to date from a page in the
browser instead of a terminal."""

PLUGIN = {
    "name": "launcher",
    "title": "Workspace launcher",
    "summary": "vixl start: a local page that opens a workspace with the system folder dialog, runs its MCP server, "
               "previews its designs, sets up agent apps on this machine and handles updates and downloads; "
               "--shortcut adds a clickable launcher.",
    "kind": "interface",
    "modules": ["agents", "commands", "documents", "picker", "server", "shortcut", "upkeep"],
    "hooks": {"cli-command": ["commands:command"], "cli-open": ["commands:opened"]},
}
