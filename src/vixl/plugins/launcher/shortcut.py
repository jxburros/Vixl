"""A clickable launcher for ``vixl start``: an applications-menu entry on Linux, an app in ~/Applications on macOS,
a Start menu shortcut on Windows. The Windows installer adds its own; this is for pip, pipx and uv installs."""

import os
from pathlib import Path
import subprocess
import sys

NAME = "Vixl"
COMMENT = "Start a Vixl workspace"
BUNDLE_ID = "com.vixl.launcher"

# Target and arguments arrive in the environment, so no path is ever part of the script.
WINDOWS_LINK = """$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($env:VIXL_LINK_PATH)
$link.TargetPath = $env:VIXL_LINK_TARGET
$link.Arguments = $env:VIXL_LINK_ARGUMENTS
$link.Description = $env:VIXL_LINK_COMMENT
$link.WindowStyle = 7
$link.Save()"""


def self_command(*, environ=None, which=None, frozen=None, executable=None):
    """The command that runs this Vixl from anywhere, as an argument list with absolute paths."""
    import shutil

    environ = os.environ if environ is None else environ
    which = which or shutil.which
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    executable = executable or sys.executable
    if frozen:
        # The installed launcher is stable across updates; the runtime beside this process is one version of it.
        root = environ.get("VIXL_MANAGED_ROOT") or environ.get("VIXL_HOME")
        stable = Path(root) / "bin" / "vixl.exe" if root else None
        return [str(stable if stable and stable.is_file() else executable)]
    beside = Path(executable).parent / ("vixl.exe" if os.name == "nt" else "vixl")
    if beside.is_file():
        return [str(beside)]
    found = which("vixl")
    return [str(Path(found).resolve())] if found else [str(executable), "-m", "vixl"]


def quoted(word):
    """One word of a desktop-entry Exec line (the specification's quoting rules)."""
    escaped = "".join("\\" + char if char in '"`$\\' else char for char in word).replace("%", "%%")
    return f'"{escaped}"' if escaped != word or any(char in word for char in " \t'><~|&;*?#()") else word


def desktop_entry(command, icon=None):
    lines = ["[Desktop Entry]", "Type=Application", f"Name={NAME}", f"Comment={COMMENT}",
             "Exec=" + " ".join(quoted(word) for word in [*command, "start"]), "Terminal=false",
             "Categories=Graphics;", "StartupNotify=false"]
    if icon:
        lines.insert(5, f"Icon={icon}")
    return "\n".join(lines) + "\n"


def app_bundle(command):
    """The two files of a minimal macOS app: ``(Info.plist text, executable script text)``."""
    import plistlib
    import shlex

    from ... import __version__

    plist = plistlib.dumps({
        "CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": NAME, "CFBundlePackageType": "APPL", "CFBundleShortVersionString": __version__,
        "CFBundleVersion": __version__,
        # No Dock icon: the script starts a server and opens the browser, and has no window of its own.
        "LSUIElement": True,
    }).decode("utf-8")
    script = "#!/bin/sh\nexec " + " ".join(shlex.quote(word) for word in [*command, "start"]) + "\n"
    return plist, script


def location(*, platform=None, home=None, environ=None):
    """Where ``install`` puts the shortcut on this platform."""
    from ...errors import require

    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    home = Path(home or Path.home())
    if platform == "darwin":
        return home / "Applications" / f"{NAME}.app"
    if platform == "win32":
        base = environ.get("APPDATA")
        require(base, "APPDATA is not set, so the Start menu folder is unknown", "unsupported")
        return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{NAME}.lnk"
    return Path(environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "applications" / "vixl.desktop"


def link_arguments(link):
    """The command-line arguments in the bytes of a Windows shortcut ("" without any), or None when it is not one.

    The format (MS-SHLLINK): a 76-byte header with the flags at 20, an optional item list and link info, then the
    strings the flags name, in order: description, relative path, working folder, arguments."""
    if len(link) < 76 or link[:4] != b"\x4c\0\0\0":
        return None
    flags = int.from_bytes(link[20:24], "little")
    at = 76
    if flags & 0x01:
        at += 2 + int.from_bytes(link[at:at + 2], "little")
    if flags & 0x02:
        at += int.from_bytes(link[at:at + 4], "little")
    width, encoding = (2, "utf-16-le") if flags & 0x80 else (1, "latin-1")
    for flag in (0x04, 0x08, 0x10, 0x20):
        if flags & flag:
            size = width * int.from_bytes(link[at:at + 2], "little")
            text = link[at + 2:at + 2 + size]
            at += 2 + size
            if flag == 0x20:
                return text.decode(encoding, "replace").strip()
    return ""


def outdated(*, platform=None, frozen=None, environ=None):
    """Whether the Windows installer's Start menu entry runs Vixl without ``start``, as installers before 0.38 made it."""
    platform = sys.platform if platform is None else platform
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    environ = os.environ if environ is None else environ
    if platform != "win32" or not frozen or not environ.get("APPDATA"):
        return False
    try:
        link = location(platform=platform, environ=environ).read_bytes()
    except OSError:
        return False
    return link_arguments(link) == "" and any("vixl.exe".encode(name) in link.lower() for name in ("ascii", "utf-16-le"))


def install(*, platform=None, home=None, environ=None, command=None, run=None):
    """Write (or refresh) the shortcut for this platform and report where it is."""
    from ...errors import require

    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    command = command or self_command(environ=environ)
    target = location(platform=platform, home=home, environ=environ)
    if platform == "darwin":
        app = target
        plist, script = app_bundle(command)
        (app / "Contents" / "MacOS").mkdir(parents=True, exist_ok=True)
        (app / "Contents" / "Info.plist").write_text(plist, encoding="utf-8", newline="\n")
        binary = app / "Contents" / "MacOS" / NAME
        binary.write_text(script, encoding="utf-8", newline="\n")
        binary.chmod(0o755)
        return {"shortcut": str(app), "open": f"Open {NAME} from the Applications folder in your home folder, or "
                                              "with Spotlight"}
    if platform == "win32":
        link = target
        link.parent.mkdir(parents=True, exist_ok=True)
        done = (run or subprocess.run)(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
             WINDOWS_LINK], capture_output=True, stdin=subprocess.DEVNULL,
            env={**environ, "VIXL_LINK_PATH": str(link), "VIXL_LINK_TARGET": command[0],
                 "VIXL_LINK_ARGUMENTS": subprocess.list2cmdline([*command[1:], "start"]),
                 "VIXL_LINK_COMMENT": COMMENT})
        require(done.returncode == 0, "Windows could not create the Start menu shortcut", "unsupported")
        return {"shortcut": str(link), "open": f"Open {NAME} from the Start menu"}
    entry = target
    entry.parent.mkdir(parents=True, exist_ok=True)
    icon = Path(__file__).resolve().parents[2] / "data" / "brand" / "favicon-dark.svg"
    entry.write_text(desktop_entry(command, icon if icon.is_file() else None), encoding="utf-8", newline="\n")
    entry.chmod(0o755)
    return {"shortcut": str(entry), "open": f"Open {NAME} from your applications menu"}
