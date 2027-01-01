"""The workspace launcher (``vixl start``): folder dialog, control page, the workspace server and the shortcut."""

import json
import os
from pathlib import Path
import plistlib
import socket
import threading
import time
import tomllib
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import pytest

from vixl import Project
from vixl.errors import VixlError
from vixl.plugins.launcher import agents, documents, picker, server, shortcut, upkeep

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
                           pick=lambda initial, dialog: ("unavailable", None), opener=lambda folder: None)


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


@pytest.mark.parametrize("platform, error", [
    ("win32", b"Add-Type : Cannot add type. Definition of new types is not supported in this language mode."),
    ("linux", b"cannot open display: :0")])
def test_a_dialog_that_fails_is_not_a_cancel(platform, error):
    """PowerShell and zenity also exit 1 when they fail. Taken for a cancel, "Open a workspace" did nothing at all;
    unavailable makes the page open its own folder browser."""
    where = dict(platform=platform, environ={"DISPLAY": ":0"}, which=lambda name: name if name == "zenity" else None,
                 frozen=True)
    assert picker.pick(run=lambda argv, **kw: done(1, err=error), **where) == ("unavailable", None)
    cancel = picker.CANCELLED if platform == "win32" else 1
    assert picker.pick(run=lambda argv, **kw: done(cancel, err=b"Gtk-WARNING"), **where) == ("cancelled", None)
    assert f"exit {picker.CANCELLED}" in picker.POWERSHELL and "exit 1" not in picker.POWERSHELL


@pytest.mark.skipif(os.name == "nt", reason="stands in for the dialog with a shell script")
def test_dismiss_closes_an_open_dialog_without_opening_the_next(tmp_path):
    script = tmp_path / "zenity"
    script.write_text(f"#!/bin/sh\ntouch '{tmp_path}/open'\nexec sleep 30\n")
    script.chmod(0o755)
    dialog, seen = picker.Dialog(), []

    def run(argv, **options):
        seen.append(argv[0])
        return dialog.run([str(script)], **options)

    result = []
    thread = threading.Thread(target=lambda: result.append(picker.pick(
        run=run, dialog=dialog, platform="linux", environ={"DISPLAY": ":0"}, which=lambda name: name, frozen=True)))
    thread.start()
    while not (tmp_path / "open").exists():
        thread.join(0.02)
    dialog.dismiss()
    thread.join(10)
    assert result == [("cancelled", None)] and seen == ["zenity"]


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


def test_another_workspace_opens_while_one_runs(launcher, tmp_path):
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
    launcher.start(str(tmp_path / "a"))
    launcher.pick = lambda initial, dialog: ("picked", str(tmp_path / "b"))
    picked = launcher.pick_folder()
    # Picking leaves the running one alone and names the choice, which start then switches to.
    assert picked["folder"] == str((tmp_path / "b").resolve()) and picked["state"]["name"] == "a"
    state = launcher.start(picked["folder"])
    assert state["status"] == "running" and state["name"] == "b"
    assert [workspace.running for workspace in FakeWorkspace.started] == [False, True]


def test_a_folder_stays_open_when_its_server_cannot_start(launcher, tmp_path):
    class Broken(FakeWorkspace):
        def start(self):
            raise VixlError("server_failed", "no")

    (tmp_path / "a").mkdir()
    launcher.serve = Broken
    with pytest.raises(VixlError):
        launcher.start(str(tmp_path / "a"))
    state = launcher.state()
    assert state["status"] == "idle" and state["name"] == "a" and state["recent"]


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


def recent_folders(launcher, *paths):
    server.write_private(launcher.directory / "workspaces.json", {"recent": [str(path) for path in paths]})


def test_an_unreadable_recent_folder_does_not_stop_the_page(served, launcher, tmp_path, monkeypatch):
    """``Path.is_dir`` raises for a folder behind one the person may not read (Python 3.11 to 3.13). The page then
    said that Vixl was not running, at every launch, because the folder stayed in the list."""
    (tmp_path / "a").mkdir()
    recent_folders(launcher, tmp_path / "locked", tmp_path / "a")
    real = Path.is_dir

    def is_dir(self, **options):
        if self.name == "locked":
            raise PermissionError(13, "Permission denied")
        return real(self, **options)

    monkeypatch.setattr(Path, "is_dir", is_dir)
    status, state = served.call("/api/state")
    assert status == 200 and [item["name"] for item in state["recent"]] == ["a"]
    assert launcher.start(str(tmp_path / "a"))["status"] == "running"


def test_a_recent_folder_that_does_not_answer_does_not_hold_up_the_page(launcher, tmp_path, monkeypatch):
    """A folder on a disconnected network drive can take a minute to answer; it appears once it does."""
    for name in ("offline", "a"):
        (tmp_path / name).mkdir()
    recent_folders(launcher, tmp_path / "offline", tmp_path / "a")
    real, answer, asked = Path.is_dir, threading.Event(), []

    def is_dir(self, **options):
        if self.name == "offline":
            asked.append(self)
            answer.wait(30)
        return real(self, **options)

    monkeypatch.setattr(Path, "is_dir", is_dir)
    try:
        before = time.monotonic()
        for _ in range(3):
            assert [item["name"] for item in launcher.state()["recent"]] == ["a"]
        assert time.monotonic() - before < 10 and len(asked) == 1
        launcher.start(str(tmp_path / "a"))  # Opening another folder does not forget the silent one.
    finally:
        answer.set()
    launcher._folders[str(tmp_path / "offline")]["thread"].join(10)
    assert [item["name"] for item in launcher.state()["recent"]] == ["a", "offline"]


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
    assert "__VIXL_" not in html and "Open a workspace" in html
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
    launcher.pick = lambda initial, dialog: ("picked", str(tmp_path / "designs"))
    status, picked = served.call("/api/pick", {})
    assert picked["result"] == "picked" and picked["state"]["name"] == "designs"
    assert picked["state"]["status"] == "idle"  # Choosing does not start it; Start does.
    launcher.pick = lambda initial, dialog: ("cancelled", None)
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


# Designs


@pytest.fixture
def designs(tmp_path):
    folder = tmp_path / "designs"
    (folder / "social").mkdir(parents=True)
    (folder / ".hidden").mkdir()
    Project(200, 100, background="#ff0000").save(folder / "poster.vixl")
    deck = Project(160, 90, background="#ffffff")
    deck.apply([{"type": "page", "action": "add", "name": name} for name in ("one", "two")])
    deck.save(folder / "social" / "deck.vixl")
    Project(10, 10).save(folder / ".hidden" / "old.vixl")
    (folder / "notes.txt").write_text("x")
    (folder / "broken.vixl").write_text("not a design")
    for age, name in enumerate(("social/deck.vixl", "poster.vixl", "broken.vixl")):
        os.utime(folder / name, (1_000_000 - age, 1_000_000 - age))
    return folder


def test_designs_are_listed_newest_first_without_hidden_folders(designs):
    found = documents.listing(designs)
    assert [(item["path"], item["folder"]) for item in found["documents"]] == [
        ("social/deck.vixl", "social"), ("poster.vixl", ""), ("broken.vixl", "")]
    assert found["truncated"] is False


def test_a_large_folder_is_listed_in_part_and_says_so(designs, monkeypatch):
    monkeypatch.setattr(documents, "MAX_DOCUMENTS", 1)
    found = documents.listing(designs)
    assert len(found["documents"]) == 1 and found["truncated"]


def test_preview_is_a_small_png_that_follows_the_file(served, launcher, designs):
    import io

    from PIL import Image

    def preview(query):
        with urlopen(Request(f"{served.base}/api/preview?{query}", headers={"X-Vixl-Key": launcher.key}),
                     timeout=20) as reply:
            assert reply.headers["Content-Type"] == "image/png"
            return Image.open(io.BytesIO(reply.read())).convert("RGB")

    assert served.call("/api/documents")[0] == 404  # No workspace is open yet.
    served.call("/api/choose", {"folder": str(designs)})  # Looking needs no running server.
    before = (designs / "poster.vixl").read_bytes()
    image = preview("path=poster.vixl&width=50")
    assert image.size == (50, 25) and image.getpixel((5, 5)) == (255, 0, 0)
    assert (designs / "poster.vixl").read_bytes() == before
    Project(200, 100, background="#0000ff").save(designs / "poster.vixl", overwrite=True)
    assert preview("path=poster.vixl&width=50").getpixel((5, 5)) == (0, 0, 255)
    assert preview("path=social/deck.vixl&page=2&width=160").size == (160, 90)
    assert served.call("/api/preview?path=poster.vixl&width=-1")[0] == 400
    status, details = served.call("/api/document?path=social/deck.vixl")
    assert status == 200 and len(details["pages"]) >= 2 and "pptx" in [item["format"] for item in details["formats"]]
    assert "pptx" not in [item["format"] for item in served.call("/api/document?path=poster.vixl")[1]["formats"]]


def test_a_broken_design_is_an_error_message_not_a_lost_connection(served, launcher, designs, monkeypatch):
    served.call("/api/choose", {"folder": str(designs)})
    status, answer = served.call("/api/document?path=broken.vixl")
    assert status == 400 and answer["error"] == "invalid_project"

    def fail(*args, **kwargs):
        raise ZeroDivisionError

    monkeypatch.setattr(launcher.documents, "preview", fail)
    assert served.call("/api/preview?path=poster.vixl")[0] == 500


def test_only_designs_inside_the_workspace_are_reachable(served, designs, tmp_path):
    Project(10, 10).save(tmp_path / "outside.vixl")
    served.call("/api/choose", {"folder": str(designs)})
    paths = ["../outside.vixl", str(tmp_path / "outside.vixl"), "notes.txt"]
    if os.name != "nt":
        (designs / "link.vixl").symlink_to(tmp_path / "outside.vixl")
        paths.append("link.vixl")
    for path in paths:
        for route in ("document", "preview"):
            assert served.call(f"/api/{route}?path={quote(path, safe='')}")[0] == 403, path
        assert served.call("/api/save-copy", {"document": path, "format": "png"})[0] == 403
        assert served.call("/api/open", {"document": path})[0] == 403


def test_a_saved_copy_never_replaces_a_file(served, launcher, designs):
    served.call("/api/choose", {"folder": str(designs)})
    copy = {"document": "poster.vixl", "format": "png"}
    assert served.call("/api/save-copy", copy) == (200, {"saved": "poster.png"})
    (designs / "poster.png").write_text("mine")
    assert served.call("/api/save-copy", copy) == (200, {"saved": "poster-2.png"})
    assert (designs / "poster.png").read_text() == "mine"
    # An image holds one page and says which; a PDF holds them all.
    deck = {"document": "social/deck.vixl", "page": 2}
    assert served.call("/api/save-copy", {**deck, "format": "png"})[1] == {"saved": "social/deck-page-2.png"}
    assert served.call("/api/save-copy", {**deck, "format": "pdf"})[1] == {"saved": "social/deck.pdf"}
    pypdf = pytest.importorskip("pypdf")
    pages = served.call("/api/document?path=social/deck.vixl")[1]["pages"]
    assert len(pypdf.PdfReader(designs / "social" / "deck.pdf").pages) == len(pages)
    assert served.call("/api/save-copy", {**copy, "format": "exe"})[0] == 400


def test_show_in_files_opens_the_folder_of_the_design(served, launcher, designs):
    opened = []
    launcher.opener = opened.append
    served.call("/api/choose", {"folder": str(designs)})
    served.call("/api/open", {"document": "social/deck.vixl"})
    assert opened == [(designs / "social").resolve()]


# Agent apps


WANTED = {"command": "/opt/vixl", "args": ["mcp", "--workspace", "/designs"]}


def app(ident, home, platform="linux", environ=None):
    return next(app for app in agents.apps(platform=platform, environ=environ or {}, home=home) if app["id"] == ident)


def test_each_platform_keeps_agent_settings_in_its_own_place(tmp_path):
    def places(platform, environ=None):
        return {item["id"]: item["file"].relative_to(tmp_path).as_posix()
                for item in agents.apps(platform=platform, environ=environ or {}, home=tmp_path)}

    mac, linux = places("darwin"), places("linux")
    assert mac["claude-desktop"] == "Library/Application Support/Claude/claude_desktop_config.json"
    assert mac["vscode"] == "Library/Application Support/Code/User/mcp.json"
    assert linux["vscode"] == ".config/Code/User/mcp.json" and linux["codex"] == ".codex/config.toml"
    assert linux["claude-code"] == ".claude.json" and linux["cursor"] == ".cursor/mcp.json"
    assert places("win32")["claude-desktop"] == "AppData/Roaming/Claude/claude_desktop_config.json"
    packaged = tmp_path / "AppData/Local/Packages/Claude_abc/LocalCache/Roaming/Claude"
    packaged.mkdir(parents=True)
    assert places("win32")["claude-desktop"].startswith("AppData/Local/Packages/Claude_abc/")
    assert not any(item["found"] for item in agents.apps(platform="linux", environ={}, home=tmp_path))


def test_connecting_changes_only_the_vixl_entry_and_keeps_a_backup(tmp_path):
    cursor = tmp_path / ".cursor" / "mcp.json"
    cursor.parent.mkdir()
    before = '{"theme": "é", "mcpServers": {"a": {"command": "b"}, "vixl": {"url": "http://x", "env": {"K": "v"}}}}'
    cursor.write_text(before, encoding="utf-8")
    if os.name != "nt":
        cursor.chmod(0o600)
    assert agents.describe(app("cursor", tmp_path), WANTED)["status"] == "other"
    agents.change(app("cursor", tmp_path), WANTED)
    # The person's own keys in the entry stay; how to reach the server is replaced.
    assert json.loads(cursor.read_text(encoding="utf-8")) == {
        "theme": "é", "mcpServers": {"a": {"command": "b"}, "vixl": {**WANTED, "env": {"K": "v"}}}}
    assert (cursor.parent / "mcp.json.vixl-backup").read_text(encoding="utf-8") == before
    if os.name != "nt":
        assert cursor.stat().st_mode & 0o777 == 0o600
    assert agents.describe(app("cursor", tmp_path), WANTED)["status"] == "ready"
    moved = {**WANTED, "args": ["mcp", "--workspace", "/other"]}
    assert agents.describe(app("cursor", tmp_path), moved) | {"file": ""} == {
        "id": "cursor", "title": "Cursor", "file": "", "status": "other", "workspace": "/designs"}
    agents.change(app("cursor", tmp_path), None)
    assert json.loads(cursor.read_text(encoding="utf-8")) == {"theme": "é", "mcpServers": {"a": {"command": "b"}}}


def test_a_new_settings_file_has_the_shape_the_app_reads(tmp_path):
    for folder in (".config/Code", ".claude", ".codex"):
        (tmp_path / folder).mkdir(parents=True)
    for ident in ("vscode", "claude-code", "codex"):
        agents.change(app(ident, tmp_path), WANTED)
    assert json.loads((tmp_path / ".config/Code/User/mcp.json").read_text()) == {
        "servers": {"vixl": {"type": "stdio", **WANTED}}}
    assert json.loads((tmp_path / ".claude.json").read_text()) == {"mcpServers": {"vixl": {"type": "stdio", **WANTED}}}
    assert tomllib.loads((tmp_path / ".codex/config.toml").read_text()) == {"mcp_servers": {"vixl": WANTED}}


def test_codex_settings_keep_their_comments_and_other_tables(tmp_path):
    config = tmp_path / ".codex" / "config.toml"
    config.parent.mkdir()
    windows = {"command": "C:\\Vixl\\vixl.exe", "args": ["mcp", "--workspace", 'C:\\Été "x"']}
    config.write_text('# mine\nmodel = "m"\n\n[mcp_servers.vixl]\ncommand = "old"\nargs = [\n  "mcp",\n]\n'
                      'startup_timeout_sec = 20\n\n[mcp_servers.vixl.env]\nK = "v"\n\n[mcp_servers.b]\n'
                      'command = "b" # keep\n', encoding="utf-8")
    agents.change(app("codex", tmp_path), windows)
    text = config.read_text(encoding="utf-8")
    assert text.startswith('# mine\nmodel = "m"\n') and 'command = "b" # keep' in text
    assert tomllib.loads(text)["mcp_servers"] == {
        "b": {"command": "b"}, "vixl": {**windows, "startup_timeout_sec": 20, "env": {"K": "v"}}}
    agents.change(app("codex", tmp_path), None)
    assert tomllib.loads(config.read_text(encoding="utf-8")) == {
        "model": "m", "mcp_servers": {"b": {"command": "b"}}}


@pytest.mark.parametrize("ident, file, text", [
    ("cursor", ".cursor/mcp.json", '{\n  // mine\n  "mcpServers": {}\n}'),
    ("cursor", ".cursor/mcp.json", '{"mcpServers": []}'),
    ("codex", ".codex/config.toml", 'mcp_servers = { b = { command = "b" } }\n'),
    ("codex", ".codex/config.toml", 'x = """\n[mcp_servers.vixl]\n"""\n'),
])
def test_settings_vixl_cannot_rewrite_faithfully_are_left_alone(tmp_path, ident, file, text):
    path = tmp_path / file
    path.parent.mkdir()
    path.write_text(text)
    with pytest.raises(VixlError) as error:
        agents.change(app(ident, tmp_path), WANTED)
    assert error.value.code == "unsupported" and str(path) in str(error.value)
    assert path.read_text() == text and [item.name for item in path.parent.iterdir()] == [path.name]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")
def test_a_linked_settings_file_stays_a_link(tmp_path):
    (tmp_path / ".cursor").mkdir()
    (tmp_path / "dotfiles.json").write_text("{}")
    link = tmp_path / ".cursor" / "mcp.json"
    link.symlink_to(tmp_path / "dotfiles.json")
    agents.change(app("cursor", tmp_path), WANTED)
    assert link.is_symlink() and "vixl" in json.loads((tmp_path / "dotfiles.json").read_text())["mcpServers"]


def test_page_connects_and_disconnects_an_app(served, tmp_path, monkeypatch):
    everything = agents.apps
    monkeypatch.setattr(agents, "apps", lambda: [
        item for item in everything(platform="linux", environ={}, home=tmp_path) if item["id"] in ("cursor", "codex")])
    (tmp_path / ".cursor").mkdir()
    (tmp_path / "designs").mkdir()
    assert served.call("/api/connect", {"app": "cursor"})[0] == 404  # No workspace to connect it to.
    served.call("/api/choose", {"folder": str(tmp_path / "designs")})

    def statuses(answer):
        return {item["id"]: item["status"] for item in answer[1]["agents"]}

    assert statuses(served.call("/api/agents")) == {"cursor": "none", "codex": "missing"}
    assert statuses(served.call("/api/connect", {"app": "cursor"}))["cursor"] == "ready"
    assert statuses(served.call("/api/disconnect", {"app": "cursor"}))["cursor"] == "none"
    assert served.call("/api/connect", {"app": "codex"})[0] == 404
    assert served.call("/api/connect", {"app": "nope"})[0] == 404


# Maintenance


def test_upkeep_without_the_windows_installer(served, tmp_path, monkeypatch):
    monkeypatch.delenv("VIXL_MANAGED_ROOT", raising=False)
    monkeypatch.setattr(shortcut, "location", lambda: tmp_path / "vixl.desktop")
    monkeypatch.setattr(shortcut, "install", lambda: {"open": "Open Vixl from your applications menu"})
    status, found = served.call("/api/upkeep")
    assert status == 200 and found["updates"]["managed"] is False and "pip" in found["updates"]["message"]
    assert found["shortcut"] == {"installed": False, "path": str(tmp_path / "vixl.desktop")}
    assert {pack["pack"] for pack in found["packs"]} == {"emojis", "fonts"}
    assert served.call("/api/upkeep", {"action": "shortcut"})[1]["message"].startswith("Open Vixl")
    assert served.call("/api/upkeep", {"action": "check-updates"})[0] == 400
    assert served.call("/api/upkeep", {"action": "rm"})[0] == 400


def test_upkeep_runs_the_managed_updater(tmp_path, monkeypatch):
    from vixl import updater

    (tmp_path / "install.json").write_text(json.dumps(
        {"protocol": 1, "current": "0.1.0", "previous": None, "pending": None, "auto": True}))
    monkeypatch.setenv("VIXL_MANAGED_ROOT", str(tmp_path))
    release = {"version": "0.2.0", "release_url": "https://example.test"}
    monkeypatch.setattr(updater, "latest", lambda: release)
    checked = upkeep.act("check-updates")
    assert checked["available"] and checked["message"] == "Vixl 0.2.0 is available."
    assert upkeep.act("updates-off")["status"]["updates"]["automatic"] is False
    release["version"] = "0.1.0"
    assert upkeep.act("update")["message"] == "Vixl 0.1.0 is the newest version."
    with pytest.raises(VixlError) as error:
        upkeep.act("roll-back")
    assert error.value.code == "update_error"


def test_upkeep_downloads_a_pack_and_clears_the_cache(monkeypatch):
    from vixl import packs, render_cache

    fetched = []
    monkeypatch.setattr(packs, "install", fetched.append)
    monkeypatch.setattr(render_cache, "clear", lambda: {"removed": 3})
    assert upkeep.act("pack", "emojis")["message"] == "Emoji artwork downloaded." and fetched == ["emojis"]
    assert upkeep.act("clear-cache")["message"] == "Removed 3 cached previews."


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


def shell_link(target, *, arguments=None, encoding="utf-16-le"):
    """A Windows shortcut with an item list, link info, a working folder and, unless None, arguments."""
    wide = encoding == "utf-16-le"
    flags = 0x01 | 0x02 | 0x10 | (0x80 if wide else 0) | (0 if arguments is None else 0x20)
    info = target.encode("ascii")
    strings = ["C:\\Users\\you\\Documents", *([] if arguments is None else [arguments])]
    return (b"\x4c\0\0\0" + bytes(16) + flags.to_bytes(4, "little") + bytes(52)
            + (6).to_bytes(2, "little") + bytes(6) + (4 + len(info)).to_bytes(4, "little") + info
            + b"".join(len(text).to_bytes(2, "little") + text.encode(encoding) for text in strings))


def start_menu(tmp_path, content):
    link = shortcut.location(platform="win32", environ={"APPDATA": str(tmp_path)})
    link.parent.mkdir(parents=True, exist_ok=True)
    link.write_bytes(content)
    return link


def test_only_the_start_menu_entry_of_an_early_installer_is_outdated(tmp_path):
    def outdated(**where):
        return shortcut.outdated(**{"platform": "win32", "frozen": True, "environ": {"APPDATA": str(tmp_path)}, **where})

    assert not outdated()  # No entry
    target = "C:\\Users\\you\\AppData\\Local\\Programs\\Vixl\\bin\\vixl.exe"
    for encoding in ("utf-16-le", "ascii"):
        for arguments in (None, ""):  # Windows may keep "no arguments" as an empty string.
            start_menu(tmp_path, shell_link(target, arguments=arguments, encoding=encoding))
            assert outdated()
        start_menu(tmp_path, shell_link(target, arguments="start", encoding=encoding))
        assert not outdated()
    assert not outdated(frozen=False) and not outdated(platform="linux") and not outdated(environ={})
    for other in (shell_link("C:\\Tools\\other.exe"), b"vixl.exe", b""):
        start_menu(tmp_path, other)
        assert not outdated()


@pytest.mark.skipif(os.name != "nt", reason="makes real Windows shortcuts")
@pytest.mark.parametrize("arguments", [None, ""])
def test_a_real_start_menu_entry_without_arguments_is_mended(tmp_path, arguments):
    import subprocess

    target = tmp_path / "bin" / "vixl.exe"
    target.parent.mkdir()
    target.write_bytes(b"")
    environ = {**os.environ, "APPDATA": str(tmp_path)}
    link = shortcut.location(environ=environ)
    link.parent.mkdir(parents=True)
    script = ("$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); "
              "$link.TargetPath = $env:TARGET; $link.WorkingDirectory = $env:TEMP; "
              + ("" if arguments is None else "$link.Arguments = ''; ") + "$link.Save()")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], check=True,
                   env={**environ, "LINK": str(link), "TARGET": str(target)})
    assert shortcut.link_arguments(link.read_bytes()) == ""
    assert shortcut.outdated(frozen=True, environ=environ)
    shortcut.install(environ=environ, command=[str(target)])
    assert shortcut.link_arguments(link.read_bytes()) == "start"
    assert not shortcut.outdated(frozen=True, environ=environ)


def test_vixl_without_a_command_mends_an_old_start_menu_entry_and_opens_the_page(tmp_path, monkeypatch):
    """Updates replace the runtime but not the entry, so clicking Vixl opened a command prompt and no page."""
    from vixl import cli

    opened, prompts, mended = [], [], []
    old = [True]
    monkeypatch.setenv("VIXL_LAUNCHER_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(shortcut, "outdated", lambda: old[0])
    monkeypatch.setattr(shortcut, "install", lambda: (mended.append(True), old.clear(), old.append(False)))
    monkeypatch.setattr(server, "serve", lambda launcher, **options: opened.append(options["browser"]))
    monkeypatch.setattr(cli, "shell", lambda options: prompts.append(True))
    assert cli.main([]) == 0
    assert (opened, mended, prompts) == ([True], [True], [])
    assert cli.main([]) == 0  # Once mended, ``vixl`` alone is the prompt again.
    assert (opened, mended, prompts) == ([True], [True], [True])

    def refuse():
        raise VixlError("unsupported", "no")

    old[0] = True
    monkeypatch.setattr(shortcut, "install", refuse)
    assert cli.main([]) == 0
    assert len(opened) == 1 and len(prompts) == 2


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
