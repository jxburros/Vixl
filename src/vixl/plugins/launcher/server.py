"""The launcher's local control page: open a workspace folder, run its MCP server, look at its designs, connect
agent apps and keep Vixl up to date.

``Launcher`` holds the state and ``serve`` answers the page on loopback with the standard library, so the launcher
needs no optional package. The workspace itself is the ordinary ``vixl mcp --http`` server, run on a thread of this
process: when the launcher goes, so does the server.

Every ``/api`` call carries the key of this run in ``X-Vixl-Key``. The page gets it from the URL fragment, which the
browser never sends, and another site cannot set the header without a preflight this server does not answer.
"""

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit

HOST = "127.0.0.1"
MCP_PORT = 8766
PORT_SPAN = 10  # The server takes the first free port from MCP_PORT, so the address stays the same run after run.
RECENT = 8
FOLDER_WAIT = 0.5  # Seconds the page waits for the recent folders; a disconnected network drive can take a minute.
IDLE_EXIT = 30 * 60  # Seconds without a page or a running workspace before the launcher stops itself.
MAX_BODY = 65536
# The page is one file with inline style and script; it may only talk back to this server.
PAGE_POLICY = ("default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
               "connect-src 'self'; base-uri 'none'; form-action 'none'")
STATUS = {"not_found": 404, "forbidden": 403}


def state_dir(environ=None, platform=None):
    """Where the launcher keeps its recent folders and the record of the running instance."""
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    if environ.get("VIXL_LAUNCHER_DIR"):
        return Path(environ["VIXL_LAUNCHER_DIR"])
    if platform == "win32" and environ.get("LOCALAPPDATA"):
        return Path(environ["LOCALAPPDATA"]) / "Vixl"
    if platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Vixl"
    return Path(environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "vixl"


def write_private(path, data):
    """Write JSON readable by this user only, replacing the file in one step."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(data, stream)
    os.replace(temporary, path)


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def port_in_use(port):
    try:
        with socket.create_connection((HOST, port), timeout=0.3):
            return True
    except OSError:
        return False


class Workspace:
    """One folder served over MCP Streamable HTTP on loopback, on a thread of this process."""

    def __init__(self, folder, port, limits=None):
        self.folder, self.port, self.limits = Path(folder), port, limits
        self.server = self.thread = self.error = None

    @property
    def url(self):
        return f"http://{HOST}:{self.port}/mcp"

    def start(self, timeout=60.0):
        import uvicorn

        from ...call_limits import CallLimits
        from ...errors import VixlError
        from ...interfaces import mcp_http_app, mcp_server
        from ...patterns import serving

        # The server ``vixl mcp --workspace DIR --http`` builds. ``local``: this server only ever listens on
        # loopback of the person's own machine, so its results may name the folder they chose.
        serving()
        server = mcp_server(None, self.limits, workspace=self.folder,
                            call_limits=CallLimits.configure(network="mcp"), local=True)
        self.server = uvicorn.Server(uvicorn.Config(mcp_http_app(server), host=HOST, port=self.port,
                                                    log_level="warning", timeout_graceful_shutdown=3))
        self.thread = threading.Thread(target=self._serve, name="vixl-workspace", daemon=True)
        self.thread.start()
        deadline = time.monotonic() + timeout
        while not self.server.started:
            if not self.thread.is_alive() or time.monotonic() > deadline:
                self.stop()
                raise VixlError("server_failed", f"The workspace server did not start on port {self.port}"
                                + (f": {self.error}" if self.error else ""))
            time.sleep(0.05)

    def _serve(self):
        try:
            self.server.run()
        except SystemExit:  # uvicorn's answer to a port it could not bind
            self.error = self.error or "the port is not available"
        except Exception as exc:  # noqa: BLE001 - reported to the page; the launcher itself keeps running
            self.error = str(exc)

    def alive(self):
        return bool(self.thread and self.thread.is_alive())

    def stop(self):
        if self.server is not None:
            self.server.should_exit = True
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(10)
            if self.thread.is_alive():
                self.server.force_exit = True
                self.thread.join(5)


def open_folder(folder):
    """Show ``folder`` in the system file manager."""
    import subprocess

    if os.name == "nt":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Launcher:
    """What the page shows and does. ``pick``, ``serve`` and ``opener`` are replaced in tests."""

    def __init__(self, *, limits=None, port=MCP_PORT, directory=None, pick=None, serve=None, opener=None):
        from .documents import Documents
        from .picker import pick as system_pick

        self.limits, self.port = limits, port
        self.directory = Path(directory) if directory else state_dir()
        self.key = secrets.token_urlsafe(24)
        # ``pick(initial, dialog)``: ``dialog.dismiss()`` closes the window it opened.
        self.pick = pick or (lambda initial, dialog: system_pick(initial, dialog=dialog))
        self.serve, self.opener = serve or Workspace, opener or open_folder
        self.documents = Documents(limits)
        self.running = None
        self.chosen = None
        self.native = True  # False once the system dialog proved unavailable: the page then browses itself.
        self.seen = time.monotonic()
        self.quit = threading.Event()
        self._lock = threading.RLock()
        self._picking = threading.Lock()
        self._dialog = None
        self._folders = {}  # Remembered path: the thread asking about it and its last answer.
        self._asking = threading.Lock()

    # Recent folders

    def recent(self):
        return [path for path, found in self.stored() if found][:RECENT]

    def stored(self):
        """The remembered paths, each with whether it is a folder now: True, False, or None while it has not answered.

        Each is asked about on its own thread and waited for ``FOLDER_WAIT`` seconds in all, because the page shows
        nothing before this answers."""
        stored = read_json(self.directory / "workspaces.json").get("recent")
        paths = [path for path in stored if isinstance(path, str)] if isinstance(stored, list) else []

        def ask(path, entry):
            try:
                entry["found"] = Path(path).is_dir()
            except (OSError, ValueError):  # Before Python 3.14 ``is_dir`` raises for a folder it may not reach.
                entry["found"] = False

        entries = []
        with self._asking:
            for path in paths:
                entry = self._folders.setdefault(path, {"found": None, "thread": None})
                if entry["thread"] is None or not entry["thread"].is_alive():
                    entry["until"] = time.monotonic() + FOLDER_WAIT
                    entry["thread"] = threading.Thread(target=ask, args=(path, entry), daemon=True)
                    entry["thread"].start()
                entries.append(entry)
        for entry in entries:
            entry["thread"].join(max(0, entry["until"] - time.monotonic()))
        return [(path, entry["found"]) for path, entry in zip(paths, entries)]

    def remember(self, folder):
        kept = [path for path, found in self.stored() if found is not False and path != str(folder)]
        paths = [str(folder), *kept][:RECENT]
        try:
            write_private(self.directory / "workspaces.json", {"recent": paths})
        except OSError:
            pass  # A read-only profile loses the recent list, not the workspace.

    # State

    def state(self):
        from ... import __version__
        from .shortcut import self_command

        recent = self.recent()
        with self._lock:
            if self.running is not None and not self.running.alive():
                self.running = None  # The server thread ended by itself.
            folder = self.running.folder if self.running else self.chosen
            start_in = folder.parent if folder else Path(recent[0]).parent if recent else None
            stdio = None
            if folder:
                command = self_command()
                stdio = {"command": command[0], "args": [*command[1:], "mcp", "--workspace", str(folder)]}
            return {
                "version": __version__,
                "status": "running" if self.running else "idle",
                "folder": str(folder) if folder else None,
                "name": folder.name if folder else None,
                "url": self.running.url if self.running else None,
                "stdio": stdio,
                "recent": [{"name": Path(path).name or path, "path": path} for path in recent],
                "start_in": str(start_in) if start_in else None,
                "native_picker": self.native,
            }

    def check(self, folder):
        """The folder as a workspace path, or a VixlError a person can act on."""
        from ...errors import require
        from ...interfaces import broad_workspace

        require(isinstance(folder, str) and folder.strip(), "Choose a folder first", "invalid_input", field="folder")
        path = Path(folder).expanduser()
        require(path.is_absolute() and path.is_dir(), "That folder no longer exists. Choose another.", "not_found",
                field="folder")
        path = path.resolve()
        require(not broad_workspace(path), "That is your whole home folder or a whole drive. Choose or create a "
                "folder inside it, such as Documents/Vixl, so an agent can only reach what is in there.",
                "unsafe_workspace", field="folder")
        return path

    def choose(self, folder):
        path = self.check(folder)
        with self._lock:
            self.chosen = path
        return self.state()

    def pick_folder(self, initial=None):
        """Run the system folder dialog. ``result`` is picked, cancelled, busy or unavailable; ``folder`` is the
        checked choice. A running workspace is left alone: starting ``folder`` is what replaces it."""
        from .picker import Dialog

        if not self._picking.acquire(blocking=False):
            return {"result": "busy", "folder": None, "state": self.state()}
        try:
            self._dialog = Dialog()
            status, folder = self.pick(initial or self.state()["start_in"], self._dialog)
        finally:
            self._dialog = None
            self._picking.release()
        if status == "unavailable":
            self.native = False
        path = self.check(folder) if status == "picked" else None
        with self._lock:
            if path and self.running is None:
                self.chosen = path
            return {"result": status, "folder": str(path) if path else None, "state": self.state()}

    def dismiss_dialog(self):
        """Close the system folder dialog, for a person who cannot find its window."""
        dialog = self._dialog
        if dialog is not None:
            dialog.dismiss()
        return {"dismissed": dialog is not None}

    def start(self, folder=None):
        from ...errors import VixlError

        with self._lock:
            path = self.check(folder if folder is not None else (str(self.chosen) if self.chosen else None))
            if self.running is not None and self.running.alive() and self.running.folder == path:
                return self.state()
            self.stop()
            # The folder is open from here on: its designs can be looked at even when the server cannot start.
            self.chosen = path
            self.remember(path)
            port = next((p for p in range(self.port, self.port + PORT_SPAN) if not port_in_use(p)), None)
            if port is None:
                raise VixlError("port_in_use", f"Ports {self.port} to {self.port + PORT_SPAN - 1} are all in use. "
                                "Close the other program using them, or another Vixl, and try again.")
            workspace = self.serve(path, port, self.limits)
            workspace.start()
            self.running = workspace
            print(f"vixl start: workspace {path} at {workspace.url}", file=sys.stderr)
            return self.state()

    def stop(self):
        with self._lock:
            if self.running is not None:
                self.chosen = self.running.folder
                self.running.stop()
                self.running = None
            return self.state()

    def folder(self):
        """The open workspace folder, running or not."""
        from ...errors import require

        with self._lock:
            folder = self.running.folder if self.running else self.chosen
        require(folder is not None and folder.is_dir(), "Open a workspace first", "not_found", field="folder")
        return folder

    def open(self, document=None):
        """Show the workspace, or the folder one of its designs is in, in the file manager."""
        from .documents import resolve

        folder = self.folder()
        shown = resolve(folder, document).parent if document else folder
        self.opener(shown)
        return {"opened": str(shown)}

    # Agent apps

    def agents(self):
        from .agents import apps, describe

        wanted = self.state()["stdio"]
        return {"agents": [describe(app, wanted) for app in apps()]}

    def connect(self, ident, remove=False):
        from ...errors import require
        from .agents import apps, change

        app = next((app for app in apps() if app["id"] == ident), None)
        require(app is not None, "No such app", "not_found", field="app")
        if not remove:
            self.folder()
        change(app, None if remove else self.state()["stdio"])
        return self.agents()

    def idle(self, now=None):
        """Whether nobody has needed the launcher for ``IDLE_EXIT`` seconds."""
        with self._lock:
            busy = self.running is not None and self.running.alive()
        return not busy and (time.monotonic() if now is None else now) - self.seen > IDLE_EXIT


def page():
    import base64

    from ... import __version__

    data = Path(__file__).resolve().parents[2] / "data" / "brand"
    html = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")
    for placeholder, filename in (("__VIXL_FAVICON__", "favicon-dark.svg"), ("__VIXL_LOGO__", "horizontal-reverse.svg")):
        encoded = base64.b64encode((data / filename).read_bytes()).decode("ascii")
        html = html.replace(placeholder, "data:image/svg+xml;base64," + encoded)
    return html.replace("__VIXL_VERSION__", __version__)


def handler(launcher, shutdown):
    """The request handler class for one launcher; ``shutdown`` stops the control server."""
    from ...errors import VixlError, require
    from . import documents, upkeep
    from .picker import listing, make_folder

    posts = {
        "/api/pick": lambda body: launcher.pick_folder(body.get("initial")),
        "/api/check": lambda body: {"folder": str(launcher.check(body.get("folder")))},
        "/api/choose": lambda body: launcher.choose(body.get("folder")),
        "/api/start": lambda body: launcher.start(body.get("folder")),
        "/api/stop": lambda body: launcher.stop(),
        "/api/open": lambda body: launcher.open(body.get("document")),
        "/api/pick-dismiss": lambda body: launcher.dismiss_dialog(),
        "/api/save-copy": lambda body: launcher.documents.save_copy(
            launcher.folder(), body.get("document"), body.get("format"), page_number(body.get("page"))),
        "/api/connect": lambda body: launcher.connect(body.get("app")),
        "/api/disconnect": lambda body: launcher.connect(body.get("app"), remove=True),
        "/api/upkeep": lambda body: upkeep.act(body.get("action"), body.get("name")),
        "/api/folder": lambda body: {"path": make_folder(body.get("parent"), body.get("name"))},
    }

    def page_number(value):
        require(value is None or type(value) is int and value > 0, "page is a page number", "invalid_input",
                field="page")
        return value

    def number(query, name):
        value = query.get(name)
        require(value is None or value.isdecimal() and len(value) < 8, f"{name} is a number", "invalid_input",
                field=name)
        return int(value) if value else None

    gets = {
        "/api/state": lambda query: launcher.state(),
        "/api/folders": lambda query: listing(query.get("path")),
        "/api/documents": lambda query: documents.listing(launcher.folder()),
        "/api/document": lambda query: launcher.documents.details(launcher.folder(), query.get("path")),
        "/api/preview": lambda query: launcher.documents.preview(
            launcher.folder(), query.get("path"), number(query, "page"), number(query, "width") or 480),
        "/api/agents": lambda query: launcher.agents(),
        "/api/upkeep": lambda query: upkeep.status(),
    }

    class Handler(BaseHTTPRequestHandler):
        server_version = "Vixl"
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):  # The page polls; a line per request would bury the console.
            pass

        def answer(self, status, body, content_type="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            if content_type.startswith("text/html"):
                self.send_header("Content-Security-Policy", PAGE_POLICY)
            self.end_headers()
            self.wfile.write(data)

        def refused(self):
            """Answer and return True unless the request names this server and carries the key of this run."""
            port = self.server.server_address[1]
            if self.headers.get("Host") not in (f"{HOST}:{port}", f"localhost:{port}"):
                self.answer(403, {"error": "forbidden", "message": "Unknown host"})
                return True
            if urlsplit(self.path).path == "/":
                return False  # The page is a static shell; its data calls carry the key.
            given = self.headers.get("X-Vixl-Key", "").encode("utf-8", "replace")
            if not hmac.compare_digest(given, launcher.key.encode("utf-8")):
                self.answer(401, {"error": "authentication_required", "message": "Open Vixl again from its shortcut"})
                return True
            launcher.seen = time.monotonic()
            return False

        def run(self, call):
            try:
                result = call()
                self.answer(200, result, "image/png" if isinstance(result, bytes) else "application/json")
            except VixlError as exc:
                self.answer(STATUS.get(exc.code, 400), exc.as_dict())
            except OSError as exc:
                self.answer(400, {"error": "io_error", "message": exc.strerror or str(exc)})
            except Exception as exc:  # noqa: BLE001 - one unreadable design must not look like a stopped launcher
                print(f"vixl start: {type(exc).__name__}: {exc}", file=sys.stderr)
                self.answer(500, {"error": "internal_error", "message": f"Something went wrong ({type(exc).__name__})"})

        def do_GET(self):
            if self.refused():
                return
            url = urlsplit(self.path)
            if url.path == "/":
                self.answer(200, page().encode("utf-8"), "text/html; charset=utf-8")
            elif url.path in gets:
                query = {name: values[0] for name, values in parse_qs(url.query).items()}
                self.run(lambda: gets[url.path](query))
            else:
                self.answer(404, {"error": "not_found", "message": "No such page"})

        def do_POST(self):
            if self.refused():
                return
            path = urlsplit(self.path).path
            length = self.headers.get("Content-Length", "")
            if not length.isdigit() or int(length) > MAX_BODY \
                    or self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                self.answer(400, {"error": "invalid_input", "message": "Send a small JSON body"})
                return
            try:
                body = json.loads(self.rfile.read(int(length)) or b"{}")
            except ValueError:
                body = None
            if not isinstance(body, dict):
                self.answer(400, {"error": "invalid_input", "message": "Send a JSON object"})
            elif path == "/api/quit":
                self.answer(200, {"quit": True})
                shutdown()
            elif path in posts:
                self.run(lambda: posts[path](body))
            else:
                self.answer(404, {"error": "not_found", "message": "No such action"})

    return Handler


class ControlServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # HTTPServer.server_bind also asks the resolver for the machine's full name (socket.getfqdn), which can
        # take many seconds on macOS and which nothing here reads.
        import socketserver

        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def running_instance(directory):
    """The page URL of a launcher that is already running for this user, or None."""
    from urllib.request import ProxyHandler, Request, build_opener

    record = read_json(Path(directory) / "launcher.json")
    port, key = record.get("port"), record.get("key")
    if not isinstance(port, int) or not isinstance(key, str):
        return None
    try:
        # No proxies: a system proxy must not be asked for an address on this machine.
        request = Request(f"http://{HOST}:{port}/api/state", headers={"X-Vixl-Key": key})
        with build_opener(ProxyHandler({})).open(request, timeout=2) as reply:
            return f"http://{HOST}:{port}/#{key}" if reply.status == 200 else None
    except (OSError, ValueError):
        return None


def serve(launcher, *, port=0, workspace=None, browser=True, ready=None):
    """Answer the page until Quit, an interrupt or ``IDLE_EXIT`` without use. ``ready(url)`` is called once the
    server listens (tests); ``workspace`` starts that folder at once."""
    stopping = threading.Event()

    def shutdown():
        if not stopping.is_set():
            stopping.set()
            threading.Thread(target=httpd.shutdown, daemon=True).start()

    def watchdog():
        while not stopping.wait(30):
            if launcher.idle():
                print("vixl start: nothing running and no page open; stopping", file=sys.stderr)
                shutdown()

    httpd = ControlServer((HOST, port), handler(launcher, shutdown))
    url = f"http://{HOST}:{httpd.server_address[1]}/#{launcher.key}"
    record = launcher.directory / "launcher.json"
    try:
        try:
            write_private(record, {"port": httpd.server_address[1], "key": launcher.key, "pid": os.getpid()})
        except OSError:
            record = None  # Without the record a second launch opens its own page; nothing else depends on it.
        if workspace:
            launcher.start(str(workspace))
        threading.Thread(target=watchdog, name="vixl-launcher-idle", daemon=True).start()
        print(f"Vixl is open at {url}\nKeep this running while you work. Choose Quit on the page, or press "
              "Ctrl+C here, to stop.", file=sys.stderr)
        if ready:
            ready(url)
        if browser:
            import webbrowser

            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    finally:
        stopping.set()
        launcher.stop()
        httpd.server_close()
        if record is not None and read_json(record).get("key") == launcher.key:
            record.unlink(missing_ok=True)
    return url
