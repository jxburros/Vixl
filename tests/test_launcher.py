"""The workspace launcher (``vixl start``): folder dialog, control page, the workspace server and the shortcut."""

import json
import os
from pathlib import Path
import plistlib
import socket
import threading
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import pytest

from vixl.errors import VixlError
from vixl.plugins.launcher import picker, server, shortcut

ROOT = Path(__file__).resolve().parents[1]


class FakeWorkspace:
    """Stands in for the MCP server thread."""

    started = []

    def __init__(self, folder, port, limits=None):
        self.folder, self.port, self.running = Path(folder), port, False

    url = property(lambda self: f"http://127.0.0.1:{self.port}/mcp")

    def start(self):
        self.running = True
        FakeWorkspace.started.append(self)

    def alive(self):
        return self.running

    def stop(self):
        self.running = False


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def launcher(tmp_path):
    FakeWorkspace.started = []
    return server.Launcher(directory=tmp_path / "state", port=free_port(), serve=FakeWorkspace,
                           pick=lambda initial: ("unavailable", None), opener=lambda folder: None)


@pytest.fixture
def served(launcher):
    """The control page on a thread: ``call(path, body=None, **headers)`` answers ``(status, JSON)``."""
    ready = threading.Event()
    found = {}

    def run():
        server.serve(launcher, browser=False, ready=lambda url: (found.update(url=url), ready.set()))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert ready.wait(10)
    base = found["url"].split("/#")[0]

    def call(path, body=None, **headers):
        headers = {"X-Vixl-Key": launcher.key, **headers}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
        try:
            with urlopen(Request(base + path, data=data, headers=headers), timeout=10) as reply:
                return reply.status, json.loads(reply.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    yield SimpleNamespace(call=call, base=base, url=found["url"], thread=thread)
    if thread.is_alive():
        call("/api/quit", {})
        thread.join(10)


def done(code, out=b"", err=b""):
    return SimpleNamespace(returncode=code, stdout=out, stderr=err)


# The system folder dialog


def test_each_platform_uses_its_own_folder_dialog():
    mac = picker.candidates("/Users/me/Designs", "Pick", platform="darwin")
    assert [name for name, *_ in mac] == ["osascript"]
    # Title and folder are arguments of the script, never spliced into it.
    assert mac[0][1][:2] == ["osascript", "-e"] and mac[0][1][-2:] == ["Pick", "/Users/me/Designs"]
    assert "Pick" not in mac[0][1][2]

    frozen = picker.candidates("C:\\Designs", "Pick", platform="win32", frozen=True)
    assert [name for name, *_ in frozen] == ["powershell"]
    assert frozen[0][2] == {"VIXL_PICK_TITLE": "Pick", "VIXL_PICK_INITIAL": "C:\\Designs"}
    assert "C:\\Designs" not in " ".join(frozen[0][1])
    assert [name for name, *_ in picker.candidates("", "Pick", platform="win32", frozen=False)] == [
        "tkinter", "powershell"]


def test_linux_dialogs_need_a_display_and_follow_the_desktop():
    assert picker.candidates("", "Pick", platform="linux", environ={}, which=lambda name: "/usr/bin/" + name) == []
    both = dict(platform="linux", which=lambda name: "/usr/bin/" + name, frozen=False)
    gnome = picker.candidates("/home/me", "Pick", environ={"DISPLAY": ":0"}, **both)
    assert [name for name, *_ in gnome] == ["zenity", "kdialog", "tkinter"]
    assert gnome[0][1][-2:] == ["--filename", "/home/me/"]
    kde = picker.candidates("", "Pick", environ={"WAYLAND_DISPLAY": "w", "XDG_CURRENT_DESKTOP": "KDE"}, **both)
    assert [name for name, *_ in kde] == ["kdialog", "zenity", "tkinter"]
    none = picker.candidates("", "Pick", platform="linux", environ={"DISPLAY": ":0"}, which=lambda name: None,
                             frozen=True)
    assert none == []


def test_pick_tells_a_choice_from_a_cancel_from_no_dialog(tmp_path):
    where = dict(platform="darwin")
    assert picker.pick(run=lambda argv, **kw: done(0, str(tmp_path).encode() + b"\n"), **where) == (
        "picked", str(tmp_path.resolve()))
    cancelled = done(1, err=b"execution error: User canceled. (-128)")
    assert picker.pick(run=lambda argv, **kw: cancelled, **where) == ("cancelled", None)
    # osascript also exits 1 when it cannot show a dialog; that is not a cancel.
    assert picker.pick(run=lambda argv, **kw: done(1, err=b"no user interaction allowed (-1713)"), **where) == (
        "unavailable", None)
    # A dialog that names a folder that is not there has not chosen one.
    assert picker.pick(run=lambda argv, **kw: done(0, b"/no/such/folder"), **where)[0] == "unavailable"


def test_pick_falls_through_to_the_next_dialog(tmp_path):
    seen = []

    def run(argv, **kw):
        seen.append(argv[0])
        if argv[0] == "zenity":
            raise FileNotFoundError("zenity")
        return done(0, str(tmp_path).encode())

    status, folder = picker.pick(run=run, platform="linux", environ={"DISPLAY": ":0"},
                                 which=lambda name: "/usr/bin/" + name, frozen=True)
    assert (status, folder, seen) == ("picked", str(tmp_path.resolve()), ["zenity", "kdialog"])


def test_tkinter_child_reports_no_display_instead_of_a_cancel(monkeypatch):
    def missing(name):
        raise ImportError(name)

    monkeypatch.setattr("importlib.import_module", missing)
    assert picker.tkinter_dialog("Pick", "") == picker.UNAVAILABLE


# The page's own folder browser


def test_listing_shows_folders_only_sorted_without_hidden_ones(tmp_path):
    for name in ("beta", "Alpha", ".cache"):
        (tmp_path / name).mkdir()
    (tmp_path / "notes.txt").write_text("x")
    found = picker.listing(str(tmp_path), home=tmp_path)
    assert [item["name"] for item in found["folders"]] == ["Alpha", "beta"]
    assert found["parent"] == str(tmp_path.resolve().parent) and found["places"][0]["name"] == "Home"
    with pytest.raises(VixlError) as error:
        picker.listing(str(tmp_path / "gone"))
    assert error.value.code == "not_found"
    with pytest.raises(VixlError):
        picker.listing("relative/path")


def test_new_folder_takes_one_plain_name(tmp_path):
    made = picker.make_folder(str(tmp_path), "  Spring launch ")
    assert Path(made) == tmp_path.resolve() / "Spring launch" and Path(made).is_dir()
    for name in ("", "..", "a/b", "a\\b", ".hidden", "Spring launch"):
        with pytest.raises(VixlError):
            picker.make_folder(str(tmp_path), name)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["Spring launch"]


# Launcher state


def test_start_serves_the_chosen_folder_and_remembers_it(launcher, tmp_path):
    folder = tmp_path / "designs"
    folder.mkdir()
    assert launcher.state()["status"] == "idle" and launcher.state()["folder"] is None
    state = launcher.start(str(folder))
    assert state["status"] == "running" and state["folder"] == str(folder.resolve())
    assert state["url"] == f"http://127.0.0.1:{launcher.port}/mcp"
    assert state["stdio"]["args"][-3:] == ["mcp", "--workspace", str(folder.resolve())]
    assert state["recent"] == [{"name": "designs", "path": str(folder.resolve())}]
    # Starting the folder that is already running does not restart it.
    launcher.start(str(folder))
    assert len(FakeWorkspace.started) == 1
    stopped = launcher.stop()
    assert stopped["status"] == "idle" and stopped["folder"] == str(folder.resolve()) and stopped["url"] is None
    # A new launcher (the next day) offers the folder again and opens the dialog beside it.
    again = server.Launcher(directory=launcher.directory, serve=FakeWorkspace).state()
    assert again["recent"][0]["path"] == str(folder.resolve()) and again["start_in"] == str(tmp_path.resolve())


def test_start_refuses_a_missing_folder_and_the_home_folder(launcher, tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    for folder, code in ((str(tmp_path / "gone"), "not_found"), (str(tmp_path), "unsafe_workspace"),
                         ("", "invalid_input"), (None, "invalid_input")):
        with pytest.raises(VixlError) as error:
            launcher.start(folder)
        assert error.value.code == code
    assert FakeWorkspace.started == [] and launcher.state()["recent"] == []


def test_a_refused_folder_leaves_the_running_workspace_alone(launcher, tmp_path):
    (tmp_path / "a").mkdir()
    launcher.start(str(tmp_path / "a"))
    with pytest.raises(VixlError):
        launcher.start(str(tmp_path / "gone"))
    assert launcher.state()["status"] == "running" and FakeWorkspace.started[0].running


def test_start_takes_the_next_port_when_the_first_is_busy(launcher, tmp_path):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", launcher.port))
        busy.listen()
        (tmp_path / "a").mkdir()
        state = launcher.start(str(tmp_path / "a"))
    assert state["url"] == f"http://127.0.0.1:{launcher.port + 1}/mcp"


def test_recent_list_drops_deleted_folders_and_keeps_the_newest_first(launcher, tmp_path):
    for name in ("a", "b", "c"):
        (tmp_path / name).mkdir()
        launcher.start(str(tmp_path / name))
    (tmp_path / "b").rmdir()
    assert [item["name"] for item in launcher.state()["recent"]] == ["c", "a"]


def test_idle_launcher_stops_itself_only_when_nothing_runs(launcher, tmp_path):
    later = launcher.seen + server.IDLE_EXIT + 1
    assert launcher.idle(later) and not launcher.idle(launcher.seen + 5)
    (tmp_path / "a").mkdir()
    launcher.start(str(tmp_path / "a"))
    assert not launcher.idle(later)


# The control page


def test_page_is_self_contained(served):
    with urlopen(served.base + "/", timeout=10) as reply:
        html = reply.read().decode()
        assert reply.headers["X-Frame-Options"] == "DENY" and reply.headers["Cache-Control"] == "no-store"
        assert "connect-src 'self'" in reply.headers["Content-Security-Policy"]
    assert "__VIXL_" not in html and "Choose folder" in html
    # No request leaves the machine: every src and href is inline data.
    assert "https://" not in html and "http://" not in html.replace("http://www.w3.org", "")
    # The key travels in the fragment, which browsers do not send, and is not in the page.
    assert served.url.endswith("/#" + served.url.split("#")[1]) and served.url.split("#")[1] not in html


def test_control_server_starts_without_looking_up_the_host_name(launcher, monkeypatch):
    """http.server asks the resolver for the machine's full name when it binds, which takes many seconds on a
    macOS machine that has not cached it; the launcher would open that much later."""
    import socket as sockets

    def lookup(*args):
        raise AssertionError("the control server resolved its host name")

    monkeypatch.setattr(sockets, "getfqdn", lookup)
    ready = threading.Event()
    found = {}
    thread = threading.Thread(daemon=True, target=lambda: server.serve(
        launcher, browser=False, ready=lambda url: (found.update(url=url), ready.set())))
    thread.start()
    assert ready.wait(10)
    with urlopen(Request(found["url"].split("/#")[0] + "/api/quit", data=b"{}", headers={
            "X-Vixl-Key": launcher.key, "Content-Type": "application/json"}), timeout=10):
        pass
    thread.join(10)
    assert not thread.is_alive()


def test_api_needs_the_key_and_this_host(served):
    assert served.call("/api/state")[0] == 200
    assert served.call("/api/state", **{"X-Vixl-Key": "wrong"})[0] == 401
    assert served.call("/api/state", **{"X-Vixl-Key": ""})[0] == 401
    # A page on another site that resolves its own name to 127.0.0.1 still sends its own Host.
    assert served.call("/api/state", Host="evil.example")[0] == 403
    # A cross-site form cannot send JSON without a preflight; anything else is refused before it acts.
    assert served.call("/api/stop", {}, **{"Content-Type": "text/plain"})[0] == 400
    assert served.call("/api/nothing", {})[0] == 404


def test_page_flow_choose_start_stop(served, launcher, tmp_path):
    folder = tmp_path / "designs"
    status, picked = served.call("/api/pick", {})
    assert (status, picked["result"]) == (200, "unavailable") and picked["state"]["native_picker"] is False
    status, listing = served.call("/api/folders?path=" + quote(str(tmp_path), safe=""))
    assert status == 200 and listing["folders"] == [{"name": "state", "path": str(tmp_path.resolve() / "state")}]
    assert served.call("/api/folder", {"parent": str(tmp_path), "name": "designs"}) == (
        200, {"path": str(folder.resolve())})
    assert served.call("/api/folder", {"parent": str(tmp_path), "name": "../up"})[0] == 400
    assert served.call("/api/choose", {"folder": str(folder)})[1]["folder"] == str(folder.resolve())
    status, state = served.call("/api/start", {"folder": str(folder)})
    assert status == 200 and state["status"] == "running" and state["url"].endswith("/mcp")
    assert served.call("/api/open", {}) == (200, {"opened": str(folder.resolve())})
    assert served.call("/api/start", {"folder": str(tmp_path / "gone")})[0] == 404
    assert served.call("/api/stop", {})[1]["status"] == "idle"


def test_native_dialog_result_selects_the_folder(served, launcher, tmp_path):
    (tmp_path / "designs").mkdir()
    launcher.pick = lambda initial: ("picked", str(tmp_path / "designs"))
    status, picked = served.call("/api/pick", {})
    assert picked["result"] == "picked" and picked["state"]["name"] == "designs"
    assert picked["state"]["status"] == "idle"  # Choosing does not start it; Start does.
    launcher.pick = lambda initial: ("cancelled", None)
    assert served.call("/api/pick", {})[1]["result"] == "cancelled"
    assert served.call("/api/state")[1]["name"] == "designs"


def test_a_second_launch_finds_the_running_one_and_quit_ends_it(served, launcher, tmp_path):
    (tmp_path / "designs").mkdir()
    served.call("/api/start", {"folder": str(tmp_path / "designs")})
    assert server.running_instance(launcher.directory) == served.url
    assert served.call("/api/quit", {}) == (200, {"quit": True})
    served.thread.join(10)
    assert not served.thread.is_alive()
    # Quit stops the workspace and removes the record, so the next launch starts fresh.
    assert not FakeWorkspace.started[0].running
    assert server.running_instance(launcher.directory) is None
    assert not (launcher.directory / "launcher.json").exists()


def test_a_stale_instance_record_is_not_a_running_launcher(tmp_path):
    server.write_private(tmp_path / "launcher.json", {"port": free_port(), "key": "k" * 32, "pid": 1})
    assert server.running_instance(tmp_path) is None
    (tmp_path / "launcher.json").write_text("not json")
    assert server.running_instance(tmp_path) is None


# The real workspace server


def test_started_workspace_answers_mcp_over_http_and_stop_frees_the_port(tmp_path):
    pytest.importorskip("uvicorn")
    folder = tmp_path / "designs"
    folder.mkdir()
    launcher = server.Launcher(directory=tmp_path / "state", port=free_port())
    try:
        state = launcher.start(str(folder))
        port = int(state["url"].split(":")[2].split("/")[0])
        request = Request(state["url"], method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"}}}).encode())
        with urlopen(request, timeout=20) as reply:
            assert reply.status == 200 and '"name":"Vixl"' in reply.read().decode().replace(" ", "")
    finally:
        launcher.stop()
    assert not server.port_in_use(port) and launcher.state()["status"] == "idle"


# The shortcut and the command


def test_linux_shortcut_is_a_desktop_entry_that_runs_vixl_start(tmp_path):
    result = shortcut.install(platform="linux", home=tmp_path, environ={},
                              command=["/opt/my tools/vixl"])
    entry = tmp_path / ".local" / "share" / "applications" / "vixl.desktop"
    assert result["shortcut"] == str(entry)
    lines = entry.read_text().splitlines()
    assert lines[0] == "[Desktop Entry]" and "Terminal=false" in lines
    assert 'Exec="/opt/my tools/vixl" start' in lines
    assert shortcut.desktop_entry(["/usr/bin/python3", "-m", "vixl"]).splitlines()[4] == (
        "Exec=/usr/bin/python3 -m vixl start")
    # Running it again refreshes the entry in place.
    shortcut.install(platform="linux", home=tmp_path, environ={}, command=["/usr/bin/vixl"])
    assert "Exec=/usr/bin/vixl start" in entry.read_text().splitlines()


def test_macos_shortcut_is_an_app_without_a_dock_icon(tmp_path):
    result = shortcut.install(platform="darwin", home=tmp_path, command=["/opt/my tools/vixl"])
    app = tmp_path / "Applications" / "Vixl.app"
    assert result["shortcut"] == str(app)
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleExecutable"] == "Vixl" and info["LSUIElement"] is True
    script = app / "Contents" / "MacOS" / "Vixl"
    assert script.read_bytes() == b"#!/bin/sh\nexec '/opt/my tools/vixl' start\n"
    if os.name != "nt":  # Windows keeps no executable bit
        assert script.stat().st_mode & 0o111


def test_windows_shortcut_passes_paths_outside_the_script(tmp_path):
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw["env"]))
        return done(0)

    result = shortcut.install(platform="win32", home=tmp_path, environ={"APPDATA": str(tmp_path)},
                              command=["C:\\Py\\python.exe", "-m", "vixl"], run=run)
    assert result["shortcut"].endswith("Vixl.lnk")
    argv, env = calls[0]
    assert env["VIXL_LINK_TARGET"] == "C:\\Py\\python.exe" and env["VIXL_LINK_ARGUMENTS"] == "-m vixl start"
    assert "python.exe" not in " ".join(argv)
    with pytest.raises(VixlError):
        shortcut.install(platform="win32", home=tmp_path, environ={"APPDATA": str(tmp_path)},
                         command=["vixl.exe"], run=lambda argv, **kw: done(1))


def test_self_command_prefers_the_stable_installed_launcher(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "vixl.exe").write_text("")
    engine = str(tmp_path / "versions" / "1" / "vixl-engine.exe")
    assert shortcut.self_command(frozen=True, executable=engine, environ={"VIXL_MANAGED_ROOT": str(tmp_path)}) == [
        str(tmp_path / "bin" / "vixl.exe")]
    assert shortcut.self_command(frozen=True, executable=engine, environ={}) == [engine]
    python = str(tmp_path / "python")
    assert shortcut.self_command(frozen=False, executable=python, environ={}, which=lambda name: None) == [
        python, "-m", "vixl"]


def test_cli_start_is_reached_through_the_plugin_hook(tmp_path, monkeypatch, capsys):
    from vixl.cli import dispatch

    monkeypatch.setenv("VIXL_LAUNCHER_DIR", str(tmp_path / "state"))
    with pytest.raises(SystemExit) as stop:
        dispatch(["start", "--help"])
    assert stop.value.code == 0 and "folder dialog" in " ".join(capsys.readouterr().out.split())
    with pytest.raises(VixlError) as error:
        dispatch(["start", "--no-browser", "--workspace", str(tmp_path / "gone")])
    assert error.value.code == "not_found"
    assert not (tmp_path / "state" / "launcher.json").exists()


def test_cli_start_with_a_workspace_serves_it_until_quit(tmp_path, monkeypatch):
    from vixl.cli import dispatch

    (tmp_path / "designs").mkdir()
    monkeypatch.setenv("VIXL_LAUNCHER_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(server, "Workspace", FakeWorkspace)
    FakeWorkspace.started = []
    result = {}
    thread = threading.Thread(target=lambda: result.update(dispatch(
        ["start", "--no-browser", "--workspace", str(tmp_path / "designs")])[0]), daemon=True)
    thread.start()
    record = tmp_path / "state" / "launcher.json"
    for _ in range(200):
        if record.exists() and FakeWorkspace.started:
            break
        thread.join(0.05)
    data = json.loads(record.read_text())
    assert FakeWorkspace.started[0].folder == (tmp_path / "designs").resolve()
    with urlopen(Request(f"http://127.0.0.1:{data['port']}/api/quit", data=b"{}", headers={
            "X-Vixl-Key": data["key"], "Content-Type": "application/json"}), timeout=10):
        pass
    thread.join(10)
    assert result == {"launcher": "stopped"} and not FakeWorkspace.started[0].running


def test_windows_start_menu_shortcut_opens_the_launcher():
    script = (ROOT / "distribution" / "windows" / "vixl.iss").read_text(encoding="utf-8")
    icon = next(line for line in script.splitlines() if line.startswith('Name: "{userprograms}\\Vixl"'))
    assert 'Parameters: "start"' in icon and "bin\\vixl.exe" in icon


def test_instance_record_is_private(tmp_path):
    server.write_private(tmp_path / "state" / "launcher.json", {"key": "secret"})
    if os.name != "nt":
        assert (tmp_path / "state" / "launcher.json").stat().st_mode & 0o077 == 0
