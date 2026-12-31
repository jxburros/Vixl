"""The operating system's folder dialog, and the folder listing behind the page's own browser when there is none.

``pick`` runs the dialog as a separate program (osascript on macOS; tkinter or PowerShell on Windows; zenity,
kdialog or tkinter on Linux), so a dialog toolkit never shares a thread with the launcher's HTTP server. It answers
``("picked", path)``, ``("cancelled", None)`` or ``("unavailable", None)``; the page then shows its own folder
browser, which ``listing`` and ``make_folder`` serve. ``dismiss`` closes the open dialog, for a person who cannot
find its window.
"""

import os
from pathlib import Path
import subprocess
import sys
import threading

TITLE = "Choose a folder for your Vixl workspace"
UNAVAILABLE = 3  # Exit code of the tkinter child when there is no tkinter or no display.
# Exit code of a cancel in the dialogs Vixl scripts itself. Not 1: PowerShell and Python also exit 1 on an error, and
# a dialog that failed must not look like a person who changed their mind.
CANCELLED = 4

APPLESCRIPT = """on run argv
    activate
    if (item 2 of argv) is "" then
        set chosen to choose folder with prompt (item 1 of argv)
    else
        set chosen to choose folder with prompt (item 1 of argv) default location (POSIX file (item 2 of argv))
    end if
    return POSIX path of chosen
end run"""

# Title and starting folder arrive in the environment, so no user text is ever part of the script.
POWERSHELL = """[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = $env:VIXL_PICK_TITLE
$dialog.ShowNewFolderButton = $true
if ($env:VIXL_PICK_INITIAL) { $dialog.SelectedPath = $env:VIXL_PICK_INITIAL }
if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    [Console]::Out.Write($dialog.SelectedPath)
    exit 0
}
exit 4"""


def candidates(initial, title, *, platform=None, environ=None, which=None, frozen=None):
    """The dialog programs to try in order: ``(name, argv, extra environment, is_cancel)``, where
    ``is_cancel(exit code, stderr)`` tells a cancel from a dialog that could not be shown."""
    import shutil

    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    which = which or shutil.which
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    initial = str(initial or "")

    def scripted(code, error):
        return code == CANCELLED

    def desktop(code, error):
        # zenity and kdialog exit 1 both for Cancel and when they cannot reach the display.
        return code == 1 and b"display" not in error.lower()

    # The frozen Windows runtime ships no tkinter and cannot run ``-m``.
    tk = None if frozen else ("tkinter", [sys.executable, "-m", __name__, title, initial], {}, scripted)
    if platform == "darwin":
        # tkinter is left out here: its dialog must own the main thread of an app bundle to come to the front.
        # osascript also exits 1 when it cannot show a dialog at all; only error -128 is "User canceled".
        return [("osascript", ["osascript", "-e", APPLESCRIPT, title, initial], {},
                 lambda code, error: code == 1 and b"-128" in error)]
    if platform == "win32":
        shell = ("powershell", ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-ExecutionPolicy",
                                "Bypass", "-Command", POWERSHELL],
                 {"VIXL_PICK_TITLE": title, "VIXL_PICK_INITIAL": initial}, scripted)
        return [item for item in (tk, shell) if item]
    if not (environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY")):
        return []
    start = initial.rstrip("/") + "/" if initial else ""
    found = []
    if which("zenity"):
        found.append(("zenity", ["zenity", "--file-selection", "--directory", "--title", title,
                                 *(["--filename", start] if start else [])], {}, desktop))
    if which("kdialog"):
        found.append(("kdialog", ["kdialog", "--getexistingdirectory", initial or str(Path.home()), "--title", title],
                      {}, desktop))
    if "KDE" in environ.get("XDG_CURRENT_DESKTOP", "").upper():
        found.sort(key=lambda item: item[0] != "kdialog")
    return found + ([tk] if tk else [])


class Dialog:
    """The dialog program that is open now, so ``dismiss`` can close it from another request."""

    def __init__(self):
        self.process, self.dismissed, self._lock = None, False, threading.Lock()

    def run(self, argv, **options):
        with self._lock:
            if self.dismissed:
                return subprocess.CompletedProcess(argv, CANCELLED, b"", b"")
            self.process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
        out, error = self.process.communicate()
        with self._lock:
            done, self.process = self.process, None
        return subprocess.CompletedProcess(argv, done.returncode, out, error)

    def dismiss(self):
        with self._lock:
            self.dismissed = True
            if self.process is not None:
                self.process.terminate()


def pick(initial=None, title=TITLE, *, dialog=None, run=None, **where):
    """Show the folder dialog and wait for it. ``run`` replaces ``Dialog.run`` in tests."""
    dialog = dialog or Dialog()
    run = run or dialog.run
    for name, argv, extra, is_cancel in candidates(initial, title, **where):
        options = {"stdin": subprocess.DEVNULL, "env": {**os.environ, **extra}}
        if os.name == "nt" and name == "powershell":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            done = run(argv, **options)
        except OSError:
            continue
        if dialog.dismissed:
            return "cancelled", None
        chosen = done.stdout.decode("utf-8-sig", "replace").strip()
        if done.returncode == 0 and chosen and Path(chosen).is_dir():
            return "picked", str(Path(chosen).resolve())
        if not chosen and is_cancel(done.returncode, done.stderr or b""):
            return "cancelled", None
    return "unavailable", None


def places(home=None):
    """Starting points for the page's folder browser: the home folder and the usual folders inside it."""
    home = Path(home or Path.home())
    found = [{"name": "Home", "path": str(home)}]
    for name in ("Desktop", "Documents", "Pictures"):
        if (home / name).is_dir():
            found.append({"name": name, "path": str(home / name)})
    return found


def listing(path=None, *, home=None):
    """The folders inside ``path`` (default: the home folder), for the page's folder browser."""
    from ...errors import require

    folder = Path(path or home or Path.home()).expanduser()
    require(folder.is_absolute() and folder.is_dir(), "That folder does not exist", "not_found", field="path")
    folder = folder.resolve()
    names = []
    try:
        for entry in os.scandir(folder):
            try:
                if entry.is_dir() and not entry.name.startswith("."):
                    names.append(entry.name)
            except OSError:
                continue
    except OSError:
        require(False, "Vixl may not read that folder", "forbidden", field="path")
    names.sort(key=str.casefold)
    return {
        "path": str(folder),
        "name": folder.name or str(folder),
        "parent": None if folder.parent == folder else str(folder.parent),
        "folders": [{"name": name, "path": str(folder / name)} for name in names],
        "places": places(home),
    }


def make_folder(parent, name):
    """Create ``name`` inside ``parent`` for the page's "New folder" button; the name is one path component."""
    from ...errors import require

    name = str(name or "").strip()
    require(name and name not in (".", "..") and not any(mark in name for mark in '/\\:*?"<>|')
            and not name.startswith("."), "Give the folder a plain name, without slashes or leading dots",
            "invalid_input", field="name")
    parent = Path(str(parent or ""))
    require(parent.is_absolute() and parent.is_dir(), "That folder does not exist", "not_found", field="parent")
    target = parent.resolve() / name
    require(not target.exists(), f"{name} already exists here", "output_exists", field="name")
    try:
        target.mkdir()
    except OSError:
        require(False, "Vixl may not create a folder there", "forbidden", field="parent")
    return str(target)


def tkinter_dialog(title, initial):
    """The tkinter child process: print the chosen folder; exit ``CANCELLED`` or, without a
    display, ``UNAVAILABLE``."""
    from importlib import import_module

    try:
        # Loaded by name: the frozen Windows runtime never takes this path and should not bundle Tk for it.
        tkinter = import_module("tkinter")
        filedialog = import_module("tkinter.filedialog")
        root = tkinter.Tk()
    except Exception:  # noqa: BLE001 - no tkinter, no Tcl or no display: the caller tries the next dialog
        return UNAVAILABLE
    root.withdraw()
    root.attributes("-topmost", True)
    chosen = filedialog.askdirectory(parent=root, title=title, initialdir=initial or None, mustexist=True)
    root.destroy()
    if not chosen:
        return CANCELLED
    sys.stdout.buffer.write(str(chosen).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(tkinter_dialog(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
