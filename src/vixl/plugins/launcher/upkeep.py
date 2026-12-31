"""Looking after the installation from the launcher page: updates, the applications-menu entry, content packs and the
preview cache. Each action is what the matching ``vixl`` command does."""

import sys

# What the packs are for, in a person's words; a pack without an entry here shows its own description.
PACKS = {
    "emojis": ("Emoji artwork", "Emoji drawn in Vixl's own style, for designs that use them."),
    "fonts": ("Vixl Originals typefaces", "Twenty typefaces made with Vixl, for designs that use them."),
}


def _updater(call):
    """``call(updater, root)`` for the Windows installer's managed installation, with a person's error."""
    from ... import updater
    from ...errors import VixlError

    try:
        return call(updater, updater.root_path())
    except updater.UpdateError as exc:
        raise VixlError("update_error", str(exc)) from exc


def status():
    from ... import __version__, packs, render_cache
    from ...errors import VixlError
    from .shortcut import location

    try:
        updates = {"managed": True, **_updater(lambda updater, root: updater.status(root))}
    except VixlError as exc:
        updates = {"managed": False, "message": str(exc).replace("`", "")}
    try:
        shortcut = location()
    except VixlError:
        shortcut = None
    cache = render_cache.info()
    found = [(name, packs.status(name)) for name in packs.PACKS]
    return {
        "version": __version__,
        "updates": updates,
        # The Windows installer adds and removes its own Start menu entry.
        "shortcut": None if getattr(sys, "frozen", False) or shortcut is None else {
            "installed": shortcut.exists(), "path": str(shortcut)},
        "packs": [{"pack": name, "title": title, "description": description, "installed": pack["installed"],
                   "bytes": pack["bytes"], "downloads": pack["downloads"] == "allowed"}
                  for name, pack in found
                  for title, description in [PACKS.get(name, (name, pack["description"]))]],
        "cache": {"entries": cache["entries"], "bytes": cache["bytes"]},
    }


def act(action, name=None):
    """Run one action and answer ``{message, status}``."""
    from ... import packs, render_cache
    from ...errors import VixlError

    if action == "check-updates":
        found = _updater(lambda updater, root: updater.update(root, check_only=True))
        message = (f"Vixl {found['latest']} is available." if found["status"] == "available"
                   else f"Vixl {found['current']} is the newest version.")
        return {"message": message, "available": found["status"] == "available", "status": status()}
    if action == "update":
        found = _updater(lambda updater, root: updater.update(root))
        message = (f"Vixl {found['current']} is installed. Quit Vixl and open it again to use it."
                   if found["status"] == "updated" else f"Vixl {found['current']} is the newest version.")
    elif action in ("updates-on", "updates-off"):
        _updater(lambda updater, root: updater.preference(root, action == "updates-on"))
        message = f"Automatic updates are {'on' if action == 'updates-on' else 'off'}."
    elif action == "roll-back":
        found = _updater(lambda updater, root: updater.rollback(root))
        message = (f"Back to Vixl {found['current']}, with automatic updates off. Quit Vixl and open it again to "
                   "use it.")
    elif action == "shortcut":
        from .shortcut import install

        message = install()["open"] + "."
    elif action == "pack":
        packs.install(name)
        message = f"{PACKS.get(name, (name,))[0]} downloaded."
    elif action == "clear-cache":
        message = f"Removed {render_cache.clear()['removed']} cached previews."
    else:
        raise VixlError("invalid_input", "No such action", field="action")
    return {"message": message, "status": status()}
