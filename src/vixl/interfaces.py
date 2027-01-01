"""Cached project sessions, fixed-project REST and workspace-scoped MCP services."""

from collections import OrderedDict
from contextlib import contextmanager
import hmac
import json
from pathlib import Path
import threading
from threading import RLock
from weakref import WeakKeyDictionary

from .calls import client_lasts, current_client, note_document
from .fileio import file_lock

from .errors import VixlError, require
from .io_policy import service_check  # noqa: F401 - moved to io_policy; importable from here for one release
from .model import Limits
from . import __version__, sdk_compat
from .project import Project
from .validation import validate


def offset_indexes(exc, indexes, start=0):
    """Rewrite an error's operation indexes (local to one segment of a batch) to their place in the whole batch."""
    def place(value):
        return indexes[value] if isinstance(value, int) and 0 <= value < len(indexes) else value

    if "operation_index" in exc.details:
        exc.details["operation_index"] = place(exc.details["operation_index"])
    for item in exc.details.get("errors", []) or []:
        if isinstance(item, dict) and "operation_index" in item:
            item["operation_index"] = place(item["operation_index"])
    return exc


NEST_TIMEOUT = 30  # Seconds a workflow holding one document waits for an earlier-sorting one (Session._exclusive).


class _Document:
    __slots__ = ("path", "project", "stamp")

    def __init__(self, path, project, stamp):
        self.path, self.project, self.stamp = path, project, stamp


def broad_workspace(folder):
    """Whether ``folder`` is the home folder or a filesystem root: too much to hand an agent by accident."""
    folder = Path(folder).resolve()
    try:
        home = Path.home().resolve()
    except (RuntimeError, OSError):
        home = None
    return folder == home or folder == Path(folder.anchor)


def refuse_broad_workspace(folder):
    """Refuse the home folder or a filesystem root as a workspace nobody chose (the current directory)."""
    require(not broad_workspace(folder), f"Refusing {folder} as the workspace: it is the home folder or a "
            "filesystem root, and no workspace was given. Pass --workspace DIR (Session(workspace=DIR)) or start "
            "in a project folder", "unsafe_workspace", field="workspace")


class Session:
    """Workspace-scoped documents kept loaded between calls.

    Several documents can be open at once (bounded LRU); every method takes an optional
    ``document`` path and otherwise uses the active document. The active document belongs to
    one MCP client session (see ``calls.py``), so clients sharing a server cannot redirect each
    other's edits; with ``require_document`` there is no active document and ``document`` is
    mandatory.

    An MCP client session is a connection, not an agent: subagents of one host share a stdio
    connection, and the protocol carries nothing that tells them apart. So an MCP call without
    ``document`` is refused (``ambiguous_document``) once its client has created, opened or
    addressed more than one document that is still open, or when it never chose one and several
    are open; a call can then only act on a document its caller named. Stateless MCP over HTTP (protocol
    2026-07-28) has no connection to remember anything for: each call names its document
    (``document_required``), and dry-run proposals are shared like those outside MCP."""

    MAX_OPEN = 8

    def __init__(self, path=None, limits=None, *, workspace=None, require_document=False):
        self.limits = limits or Limits()
        self.workspace = Path(workspace or (Path(path).resolve().parent if path else Path.cwd())).resolve()
        require(self.workspace.is_dir(), "Workspace must be an existing directory")
        if workspace is None and path is None:
            refuse_broad_workspace(self.workspace)
        self.require_document = require_document
        # A local server (vixl mcp over stdio) runs on the caller's own machine: its results may name the
        # workspace folder. Network and embedded servers keep the absolute location private (#676, #801).
        self.local = False
        self._path = None  # The server-wide default: the document it started with, or set outside MCP.
        self._client_paths = WeakKeyDictionary()
        self._client_seen = WeakKeyDictionary()  # Client -> documents it created, opened or named, by recency.
        # Dry-run proposals a client may commit by ID (``apply_reviewed(proposal=...)``): the newest PROPOSALS per
        # client, and one shared list outside MCP and for stateless MCP requests.
        self._client_proposals = WeakKeyDictionary()
        self._proposals = OrderedDict()
        self.documents = {}
        # Each document's render caches, kept when the document is reloaded (it changed on disk, a call
        # failed, or it was closed and opened again): keys are content-addressed, so a reload re-renders
        # only what changed.
        self._render_caches = OrderedDict()
        # Locks, always taken in this order and never the other way: ``_mutex`` (held by workflows that act on
        # several documents at once, to exclude each other), a document's own lock (``_exclusive``; one call at
        # a time per document, while calls on other documents run in parallel), its file lock, and
        # ``_registry`` (the open documents, the per-client maps and these locks; held only briefly).
        self._mutex = RLock()
        self._registry = RLock()
        self._document_locks = {}
        self._held = threading.local()  # The documents this thread holds, in the order it took them.
        if path:
            self.open(path if workspace else Path(path).resolve())

    @property
    def path(self):
        client = current_client()
        return self._path if client is None else self._client_paths.get(client, self._path)

    @path.setter
    def path(self, value):
        client = current_client()
        if client is None:
            self._path = value
        else:
            self._client_paths[client] = value

    def active(self):
        """The calling client's active document, unless the server insists on ``document=``."""
        with self._registry:
            return self._active()

    def _active(self):
        require(
            not self.require_document,
            "document= is required on this server (started with --require-document); pass the .vixl path",
            "document_required",
            field="document",
        )
        client = current_client()
        if client is not None:
            # ``documents`` is a cache (a failed call or the LRU drops entries), so what a connection has touched
            # is tracked apart from it and forgotten only when the document is closed.
            own = self._client_paths.get(client)
            mine = [path for path in self._client_seen.get(client, ()) if path.exists()]
            if [path for path in mine if path != own]:
                self._ambiguous(own, mine)
            if client not in self._client_paths and len(everyone := self._open_paths()) > 1:
                self._ambiguous(None, everyone)
        if self.path is None and not client_lasts():
            names = [self.relative(path) for path in self._open_paths()]
            raise VixlError(
                "document_required",
                "This MCP connection is stateless, so no document stays active between calls; pass document= with the "
                ".vixl path",
                field="document",
                **({"documents": names, "suggestions": [f"document={name!r}" for name in names]} if names else {}),
            )
        require(self.path is not None, "Create or open a document first", "no_project")
        return self.path

    def _open_paths(self):
        paths = dict.fromkeys(self.documents)
        for seen in self._client_seen.values():
            paths.update(seen)
        if self._path is not None:
            paths[self._path] = True
        return [path for path in paths if path.exists()]

    def _ambiguous(self, own, paths):
        names = [self.relative(path) for path in reversed(paths)]
        active = f" This connection last created or opened {self.relative(own)}." if own is not None else ""
        raise VixlError(
            "ambiguous_document",
            f"{len(names)} documents are open ({', '.join(names)}) and this call did not name one. Clients sharing "
            f"one connection (subagents, for example) share its active document, so a call without document= "
            f"could act on another caller's file.{active} Pass document= with the .vixl path you mean.",
            field="document",
            documents=names,
            suggestions=[f"document={name!r}" for name in names],
        )

    def _seen(self, path):
        client = current_client()
        if client is not None:
            seen = self._client_seen.setdefault(client, {})  # Under ``_registry``.
            seen.pop(path, None)
            seen[path] = True
            while len(seen) > 2 * self.MAX_OPEN:  # Two are enough to refuse; keep the most recent.
                del seen[next(iter(seen))]

    def resolve(self, path):
        require("\0" not in str(path), "Path contains a NUL byte", "invalid_input", field="path")
        resolved = (self.workspace / path).resolve()
        require(resolved.is_relative_to(self.workspace), "Path is outside the workspace", "forbidden", field="path")
        return resolved

    def relative(self, path):
        # Reported paths use "/" on every platform (Windows accepts it when a client passes one back).
        return Path(path).relative_to(self.workspace).as_posix()

    @staticmethod
    def stamp(path):
        from .fileio import stamp

        return stamp(path)

    def load(self, path):
        """``Project.load`` that carries the document's previous render caches over."""
        project = Project.load(path, limits=self.limits)
        with self._registry:
            kept = self._render_caches.pop(path, None)
            if kept is not None:
                project._cache, project._paint_cache = kept
            self._render_caches[path] = (project._cache, project._paint_cache)
            while len(self._render_caches) > 2 * self.MAX_OPEN:
                self._render_caches.popitem(last=False)
        return project

    def _remember(self, path, project, stamp):
        project._workspace = self.workspace
        with self._registry:
            self._keep(path, _Document(path, project, stamp))
            self.path = path
            self._seen(path)
        note_document(path)

    def _keep(self, path, entry):
        """Make ``entry`` the most recent open document, dropping the oldest past ``MAX_OPEN`` (under
        ``_registry``). Dropping one that another thread is using is safe: that thread keeps its own reference,
        everything is saved, and the next call reloads it."""
        self.documents.pop(path, None)
        self.documents[path] = entry
        while len(self.documents) > self.MAX_OPEN:
            oldest = next(iter(self.documents))
            if oldest in (path, self.path):
                break
            del self.documents[oldest]

    @contextmanager
    def _exclusive(self, path):
        """Hold ``path``'s document lock and its file lock. A thread that already holds another document (a
        workflow that opens a second one) blocks only for a document that sorts after every one it holds; for
        an earlier one it waits at most ``NEST_TIMEOUT`` and then fails with ``document_busy``, so two threads
        that take the same pair in opposite order cannot wait for each other for ever."""
        with self._registry:
            lock = self._document_locks.setdefault(path, RLock())
        held = self._held.__dict__.setdefault("paths", [])
        if any(other > path for other in held if other != path):
            require(lock.acquire(timeout=NEST_TIMEOUT), f"{self.relative(path)} is busy with another call; retry",
                    "document_busy", field="document")
        else:
            lock.acquire()
        held.append(path)
        try:
            with file_lock(str(path)):
                yield
        finally:
            held.pop()
            lock.release()

    def open(self, path):
        """Open a document and return its summary."""
        resolved = self.resolve(path)
        require(resolved.is_file(), f"Document does not exist: {path}", "not_found", field="path")
        with self._exclusive(resolved):
            project = self.load(resolved)
            self._remember(resolved, project, self.stamp(resolved))
        return self.summary(project)

    def create(self, path, width=None, height=None, background=None, *, size=None, purpose=None, dpi=None,
               orientation=None, bleed=False, seed=None, variety=None, workspace_fonts=True, house_style=None):
        """Create and save a document through ``creation.create``; the summary adds ``creation`` (size,
        background and fonts chosen, and why) and ``workspace_fonts`` (the ``brand.json`` fonts embedded)."""
        resolved = self.resolve(path)
        require(resolved.suffix.lower() == ".vixl", "Document path must end in .vixl", field="path")
        from .creation import resolve_size

        resolve_size(width, height, size, purpose)  # a bad request must not leave directories behind
        from .variety import house_style_off

        house_style_off(house_style, self.workspace)
        self.make_parent(resolved)
        with self._exclusive(resolved):
            require(not resolved.exists(), "Destination already exists; open it instead", field="path")
            report = {}
            project = self.new_project(width, height, background, size=size, purpose=purpose, dpi=dpi,
                                       orientation=orientation, bleed=bleed, seed=seed, variety=variety,
                                       workspace_fonts=workspace_fonts, report=report, house_style=house_style)
            project.save(resolved)
            self._remember(resolved, project, self.stamp(resolved))
        return {**self.summary(project), **report}

    def new_project(self, width=None, height=None, background=None, *, size=None, purpose=None, dpi=None,
                    orientation=None, bleed=False, seed=None, variety=None, workspace_fonts=False, report=None,
                    house_style=None):
        """An unsaved document as ``create`` makes it (``creation.create``): from a named size, width/height,
        a purpose or nothing (1080×1080), with the workspace's design defaults. ``report`` receives
        ``creation`` and ``workspace_fonts``."""
        from .creation import create

        return create(width, height, background, size=size, purpose=purpose, dpi=dpi, orientation=orientation,
                      bleed=bleed, seed=seed, variety=variety, workspace=self.workspace, remember=True,
                      workspace_fonts=workspace_fonts, limits=self.limits, report=report, house_style=house_style)

    def make_parent(self, path):
        """Create the missing directories above ``path`` (always inside the workspace: ``resolve``
        has already rejected anything else, symlinks included)."""
        require(
            not path.parent.exists() or path.parent.is_dir(),
            f"{self.relative(path.parent)} exists and is not a directory", field="path",
        )
        path.parent.mkdir(parents=True, exist_ok=True)

    def close(self, document=None):
        with self._registry:
            require(document is not None or current_client() is not None or len(self.documents) <= 1,
                    "Several documents are open; pass document explicitly to close one", "ambiguous_document",
                    field="document", documents=[self.relative(path) for path in self.documents])
            path = self.resolve(document) if document else self.active()
            client = current_client()
            mine = self._client_seen.get(client, {}) if client is not None else {}
            # A document this connection touched counts as open even when the cache has dropped it.
            require(path in self.documents or path in mine, "Document is not open", "no_project", field="document")
            note_document(path)
            self.documents.pop(path, None)
            for seen in self._client_seen.values():
                seen.pop(path, None)
            if self.path == path:
                # Another client's document must not become this client's active one.
                pool = self.documents if client is None else [p for p in mine if p.exists()]
                self.path = next(reversed(pool), None)
            return self.open_documents()

    def forget(self, path):
        """Drop ``path`` from the open documents (its file was replaced or removed outside a call); the next call
        that names it loads it again."""
        with self._registry:
            self.documents.pop(path, None)
            for seen in self._client_seen.values():
                seen.pop(path, None)
            if self._path == path:
                self._path = None

    def open_documents(self):
        with self._registry:
            return {
                "active": self.relative(self.path) if self.path else None,
                "open": [self.relative(path) for path in self.documents],
            }

    def summary(self, project, path=None):
        return {
            "path": self.relative(path or self.path),
            "canvas": project.state["canvas"],
            "layer_count": len(project.state["layers"]),
            "head": project.head,
            **({"design_defaults": project.state["design_defaults"]} if "design_defaults" in project.state else {}),
        }

    @contextmanager
    def project(self, write=False, document=None):
        """The document, loaded once and kept between calls, held exclusively for the ``with`` block: calls on
        one document run one at a time (and cooperating CLI and service writers wait on its file lock), calls
        on different documents in parallel. Revalidate only when the file on disk changes."""
        with self._registry:
            if document:
                path = self.resolve(document)
                require(path.suffix.lower() == ".vixl", "Document path must end in .vixl", field="document")
                if path not in self.documents:
                    require(path.is_file(), f"Document does not exist: {document}", "not_found", field="document")
                self._seen(path)
            else:
                path = self._active()
        note_document(path)
        with self._exclusive(path):
            with self._registry:
                entry = self.documents.get(path)
            try:
                stamp = self.stamp(path)
                if entry is None or entry.project is None or stamp != entry.stamp:
                    entry = _Document(path, self.load(path), stamp)
                # Addressing a document explicitly keeps it open but does not change the active one.
                with self._registry:
                    self._keep(path, entry)
                project = entry.project
                project._workspace = self.workspace
                revision = project._revision
                yield project
                if write:
                    project.save()
                if project._revision != revision:
                    entry.stamp = self.stamp(path)
            except BaseException:
                # A failed provider, operation or save must never leave unsaved cached state.
                with self._registry:
                    if self.documents.get(path) is entry:
                        self.documents.pop(path, None)
                    if self.path == path and not path.exists():
                        self.path = None
                raise

    def inspect(self, target=None, document=None):
        with self.project(document=document) as p:
            return p.inspect(target)

    def load_operations(self, path):
        """Operations from a workspace JSON file (array, or an object with ``operations``) or a JSONL file
        (one operation per line; a bad line is reported with its line number)."""
        import json

        from .assets import read_bounded

        resolved = self.resolve(path)
        require(resolved.is_file(), f"No operations file at {path!r}", "not_found", field="operations_path")
        text = read_bounded(resolved, 8 * 1024 * 1024).decode("utf-8-sig", "replace")
        if resolved.suffix.lower() in (".jsonl", ".ndjson"):
            operations = []
            for number, line in enumerate(text.splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except ValueError as exc:
                    raise VixlError("invalid_json", f"{path} line {number}: {exc}", field="operations_path") from exc
                require(isinstance(item, dict), f"{path} line {number}: expected one operation object per line",
                        "invalid_json", field="operations_path")
                operations.append(item)
            return operations
        try:
            loaded = json.loads(text)
        except ValueError as exc:
            raise VixlError("invalid_json", f"{path}: {exc}", field="operations_path") from exc
        return loaded

    def apply(self, operations, dry_run=False, detail="compact", document=None, operations_path=None, expect_head=None,
              defaults=None):
        return self.apply_reviewed(operations, dry_run, detail, document, operations_path, expect_head=expect_head,
                                   defaults=defaults)[0]

    PROPOSALS = 16  # dry-run proposals remembered per client, newest first

    def _proposal_store(self):
        client = current_client()
        if client is None or not client_lasts():
            return self._proposals
        return self._client_proposals.setdefault(client, OrderedDict())

    def propose(self, document, head, operations, options):
        """Remember a dry run so ``apply_reviewed(proposal=ID)`` can commit it later; returns its ID (a hash of
        the operations, the head and the review options, so the same dry run twice gives the same ID)."""
        from .hashing import content_hash

        record = {"document": None if document is None else str(document), "head": head, "operations": operations,
                  "options": options}
        ident = "prop_" + content_hash(record, default=str)[:16]
        with self._registry:
            store = self._proposal_store()
            store.pop(ident, None)
            store[ident] = record
            while len(store) > self.PROPOSALS:
                store.popitem(last=False)
        return ident

    def proposal(self, ident):
        """The remembered dry run ``ident`` (raises ``unknown_proposal``); it stays remembered until committed."""
        with self._registry:
            record = self._proposal_store().get(ident)
        require(record is not None, f"Unknown proposal {ident!r}: dry runs are remembered for the last "
                f"{self.PROPOSALS} per session; run the dry run again", "unknown_proposal", field="proposal")
        return record

    def forget_proposal(self, ident):
        with self._registry:
            self._proposal_store().pop(ident, None)

    def apply_reviewed(self, operations, dry_run=False, detail="compact", document=None, operations_path=None,
                       check=None, preview=None, budget=None, suites=None, repair=None, expect_head=None,
                       defaults=None):
        """apply, plus the optional ``check`` findings, attached ``suites`` and ``preview`` PNG of the result
        (checks.apply_reviewed): returns ``(result, PNG bytes or None)``. The result carries the document's
        ``head`` afterwards (unchanged by a dry run). ``expect_head`` refuses the batch (``stale_proposal``) when
        the document's head is another revision, checked under the document's lock. ``defaults`` ({font, fill,
        stroke, size}) fills the batch's creation operations that leave those fields open (Project.apply)."""
        from .normalize import with_defaults

        with with_defaults(defaults):
            return self._apply_reviewed(operations, dry_run, detail, document, operations_path, check=check,
                                        preview=preview, budget=budget, suites=suites, repair=repair,
                                        expect_head=expect_head)

    def _apply_reviewed(self, operations, dry_run=False, detail="compact", document=None, operations_path=None,
                        check=None, preview=None, budget=None, suites=None, repair=None, expect_head=None):
        from .checks import apply_reviewed

        if operations_path is not None:
            require(operations is None, "Pass operations or operations_path, not both", field="operations_path")
            operations = self.load_operations(operations_path)
        if isinstance(operations, dict):
            single = "type" in operations or "operation" in operations
            operations = [operations] if single else operations.get("operations", [operations])
        require(isinstance(operations, list), "Expected operation array")
        from .steps import is_step

        if any(is_step(op) for op in operations):
            return self.apply_steps(operations, dry_run, detail, document, check=check, preview=preview,
                                    budget=budget, suites=suites, repair=repair, expect_head=expect_head)
        with self.project(write=not dry_run, document=document) as p:
            from .service_fonts import checker

            self._expect_head(p, expect_head)
            result, image = apply_reviewed(p, operations, dry_run=dry_run, detail=detail, check=check,
                                           preview=preview, validate=checker(p, service_check), budget=budget,
                                           suites=suites, repair=repair)
            result.setdefault("head", p.head)
            return result, image

    @staticmethod
    def _expect_head(project, expect_head):
        if expect_head is not None and project is not None:
            require(project.head == expect_head,
                    f"The document changed since the dry run (head {project.head}, proposal expected "
                    f"{expect_head}); run the dry run again on the current document", "stale_proposal",
                    field="proposal", head=project.head, expected=expect_head)

    def apply_steps(self, operations, dry_run, detail, document, **review):
        """A batch that mixes operations with session steps (steps.py): every item applies, in order, to one
        candidate copy that replaces the document only when all succeeded. Workspace-scoped font steps run after."""
        from .steps import is_step, workspace_scoped

        if any(not (is_step(op) and workspace_scoped(op)) for op in operations):
            with self.project(write=not dry_run, document=document) as p:
                return self.apply_steps_to(p, operations, dry_run, detail, **review)
        review.pop("expect_head", None)
        return self.apply_steps_to(None, operations, dry_run, detail, **review)

    def apply_steps_to(self, p, operations, dry_run, detail, expect_head=None, **review):
        """apply_steps on a document the caller has loaded (``p``; None when every item is a workspace step):
        the CLI runs ``vixl apply`` batches with steps through it and saves ``p`` itself."""
        from .checks import apply_reviewed
        from .service_fonts import checker
        from .steps import is_step, run, workspace_scoped

        self._expect_head(p, expect_head)
        later = [(index, op) for index, op in enumerate(operations) if is_step(op) and workspace_scoped(op)]
        items = [(index, op) for index, op in enumerate(operations) if not (is_step(op) and workspace_scoped(op))]
        steps, result, image = [], {"success": True}, None
        if items:
            candidate = p.clone()
            validate = checker(candidate, service_check)
            segment = []

            def flush(final=False):
                nonlocal result, image
                if not segment and not final:
                    return
                start = segment[0][0] if segment else 0
                ops = [op for _, op in segment]
                try:
                    if final:
                        result, image = apply_reviewed(candidate, ops, detail=detail, validate=validate, **review)
                    else:
                        candidate.apply(ops, detail=detail, validator=validate)
                except VixlError as exc:
                    offset_indexes(exc, [index for index, _ in segment], start)
                    raise
                segment.clear()

            for index, op in items:
                if not is_step(op):
                    segment.append((index, op))
                    continue
                flush()
                kind, value, expanded = run(self, candidate, op, index)
                if expanded is not None:
                    segment.extend((index, item) for item in expanded)
                steps.append({"index": index, "type": kind, **({"result": value} if value is not None else {})})
            flush(final=True)
            result["dry_run"] = dry_run
            if not dry_run:
                p.__dict__.update(candidate.__dict__)
            result.setdefault("head", p.head)
        elif any(review.get(key) for key in ("check", "preview", "suites", "repair")):
            raise VixlError("invalid_operation", "check, preview, suites and repair need document operations; this "
                            "batch only changes workspace defaults", field="check")
        for index, op in later:
            kind, value, _ = run(self, None, op, index) if not dry_run else (op["type"], {"dry_run": True}, None)
            steps.append({"index": index, "type": kind, "result": value})
        result["steps"] = steps
        return result, image

    def render(self, variables=None, artboard=None, comp=None, document=None):
        with self.project(document=document) as p:
            return p.export(variables=variables, artboard=artboard, comp=comp, format="PNG")

    def measure_spacing(self, document=None, **options):
        with self.project(document=document) as p:
            return p.measure_spacing(**options)

    def measure(self, document=None, **options):
        with self.project(document=document) as p:
            return p.measure(**options)

    def check(self, document=None, **options):
        # A form sample is read from disk: confine it to the workspace for every service (MCP and REST).
        sample = options.get("sample")
        if sample not in (None, "worst"):
            require(isinstance(sample, str), "sample must be 'worst' or a workspace CSV path", field="sample")
            options["sample"] = str(self.resolve(sample))
        # repair writes (one undoable batch); a plain check only reads.
        with self.project(write=bool(options.get("repair")), document=document) as p:
            return p.check(**options)

    def validate(self, profile=None, rules=None, document=None, **options):
        with self.project(document=document) as p:
            return validate(p, profile, rules, **options)

    def history(self, action="list", ref=None, count=1, document=None, *, dry_run=False, fonts=True):
        """Navigate history. ``compact`` squashes it to the current state and drops unused embedded
        files (``dry_run`` reports what it would drop; ``fonts`` False keeps unused registered fonts)."""
        require(
            action
            in ("list", "undo", "redo", "branch", "checkpoint", "checkout", "begin", "commit", "rollback", "compact"),
            "Unknown history action",
            field="action",
        )
        with self.project(write=action != "list" and not (action == "compact" and dry_run), document=document) as p:
            compacted = p.compact(fonts=fonts, dry_run=dry_run) if action == "compact" else None
            steps = None
            if action in ("undo", "redo"):
                steps = getattr(p, action)(count)
            elif action in ("branch", "checkpoint", "checkout"):
                require(ref, f"History {action} requires ref", field="ref")
                getattr(p, action)(ref)
            elif action in ("begin", "commit", "rollback"):
                getattr(p, action)()
            return {
                **({action: steps} if steps is not None else {}),
                **({"notes": [f"{action} {count}: only {steps} step(s) were available"]}
                   if steps is not None and steps < count else {}),
                "head": p.head,
                "branch": p.current_branch,
                "branches": p.branches,
                "checkpoints": p.checkpoints,
                "nodes": [{k: v for k, v in node.items() if k not in ("state", "delta")} for node in p.nodes.values()],
                **({"compact": compacted} if compacted else {}),
            }

    def import_image(self, data=None, name="image", document=None, *, url=None, source=None, credit=None,
                     license=None):
        """Embed image bytes, or download ``url`` first (outside the document lock)."""
        from .image_import import attribution, fetch_image, import_image

        require((data is None) != (url is None), "Provide exactly one of image bytes or url", field="url")
        attribution(credit, license)
        if url is not None:
            data, source = fetch_image(url, self.limits)
        with self.project(write=True, document=document) as p:
            return import_image(p, data, name, source=source, credit=credit, license=license)

    def ai(self, command, args, document=None):
        from .plugins.ai.ai import ai_command

        require(command in ("ask", "generate", "ai", "select", "detect", "ocr"), "Unsupported AI command")
        require(isinstance(args, list) and all(isinstance(x, str) for x in args), "AI args must be strings")
        require(not any(x in ("-h", "--help") for x in args), "Help flags are not service commands")
        with self.project(document=document) as p:
            result, changed = ai_command(p, command, args)
            if changed:
                p.save()
            if command in ("detect", "ocr") or (command == "ai" and args[:1] == ["describe"]):
                from .untrusted import mark_analysis

                mark_analysis(result)
            return result


async def profiled_response(response, run):
    """A REST response with ``run``'s render profile: in the ``X-Vixl-Profile`` header (compact, the slowest
    layers first) and, for a JSON object body, as ``render_profile`` in the body too."""
    import json

    from fastapi.responses import Response

    report = run.report()
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
    summary = {**report, "layers": report["layers"][:5], "renders": report["renders"][-3:]}
    headers["x-vixl-profile"] = json.dumps(summary, separators=(",", ":"))[:6000]
    body = b"".join([chunk async for chunk in response.body_iterator])
    media = response.headers.get("content-type", "")
    if media.startswith("application/json"):
        try:
            value = json.loads(body)
        except ValueError:
            value = None
        if isinstance(value, dict):
            value["render_profile"] = report
            body = json.dumps(value).encode()
    return Response(body, status_code=response.status_code, headers=headers, media_type=media or None)


class BodyLimit:
    """ASGI middleware: read the request body up to ``maximum(path)`` bytes, answer 413 past it (before reading at
    all when Content-Length says so), and replay the buffered body to the app. Starlette's request object cannot be
    handed a body through its public API, so the replay goes through ``receive``."""

    def __init__(self, app, maximum):
        self.app, self.maximum = app, maximum

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        maximum = self.maximum(scope["path"])
        headers = dict(scope.get("headers") or ())
        declared = headers.get(b"content-length", b"").decode("latin-1")
        if declared.isdigit() and int(declared) > maximum:
            return await self.refuse(maximum, send)
        body, more = bytearray(), True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            body.extend(message.get("body", b""))
            more = message.get("more_body", False)
            if len(body) > maximum:
                return await self.refuse(maximum, send)
        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()  # After the body: the disconnect, when it comes.
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        return await self.app(scope, replay, send)

    @staticmethod
    async def refuse(maximum, send):
        error = VixlError("resource_limit", f"The request body is larger than {maximum:,} bytes; send a smaller body "
                          "(downsample images, split operations into several batches)", limit=maximum).as_dict()
        payload = json.dumps(error).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode()),
                                (b"connection", b"close")]})
        await send({"type": "http.response.body", "body": payload})


def create_app(path, *, token=None, limits=None, call_limits=None):
    """The REST app for one document. ``call_limits`` (default: from the environment, see ``call_limits.py``)
    bounds each call: a timeout after which a call answers 202 with a job, an export page and megapixel cap
    and the heavy calls running at once in the workspace."""
    try:
        from fastapi import FastAPI, Query, Request
        from fastapi.responses import JSONResponse, Response
        from starlette.middleware.trustedhost import TrustedHostMiddleware
    except ImportError as exc:
        raise VixlError("missing_dependency", "Install vixl-engine[server]") from exc
    import asyncio
    import functools

    from .call_limits import BoundedExecutor, CallLimits, Limiter, RestJobs, check_export, detached
    from .untrusted import mark

    require_token(token)
    failures = Failures()
    CHECK_FIELDS, MEASURE_FIELDS, SPACING_FIELDS = route_fields()
    call_limits = call_limits if call_limits is not None else CallLimits.configure()
    session = Session(path, call_limits.apply_to(limits or Limits()))
    session.call_limits = call_limits
    jobs = RestJobs(call_limits.hard_timeout)
    workers = BoundedExecutor(16)

    limiter = Limiter(call_limits, jobs, workers)

    async def run_limited(route, fn, *args, **kwargs):
        """Run a heavy call: counted against max_concurrent, detached into a job after the timeout and cancelled
        at its next checkpoint after the hard timeout (call_limits.Limiter)."""
        outcome, value = await limiter.run(session.workspace, route, fn, *args, **kwargs)
        if outcome == "job":
            return JSONResponse(detached(value, route, call_limits.timeout), status_code=202,
                                headers={"Location": f"/jobs/{value}", "Retry-After": "3"})
        return value

    def limited(fn):
        """A heavy route whose handler is the work. A handler that reads the request body first is ``async`` and
        passes its work to ``run_limited`` itself."""
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            return await run_limited(fn.__name__, fn, *args, **kwargs)

        return wrapper
    app = FastAPI(title="Vixl Engine", version=__version__)

    def body_limit(path):
        maximum = session.limits.max_asset_bytes if path in ("/assets", "/fonts", "/import") else 1024 * 1024
        return min(maximum, 16 * 1024 * 1024) if path == "/fonts" else maximum

    # Added first, so it runs inside the guard below: an unauthorized request is refused before its body is read.
    app.add_middleware(BodyLimit, maximum=body_limit)
    if not token:
        app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"]
        )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.url.path != "/view" and token:  # /view is a static shell; its data calls carry the token.
            refused = authorize(request, token, JSONResponse, failures)
            if refused is not None:
                return refused
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"error": "cross_origin_forbidden"}, status_code=403)
        from . import profiling

        if not profiling.enabled():
            return await call_next(request)
        with profiling.profile() as run:
            response = await call_next(request)
        return await profiled_response(response, run)

    @app.exception_handler(VixlError)
    async def vixl_error(request: Request, exc: VixlError):
        status = 403 if exc.code == "forbidden" else 400
        if exc.code == "limit_exceeded":
            status = {"max_concurrent": 429, "max_queue": 503}.get(exc.details.get("limit"), 413)
        return JSONResponse(exc.as_dict(), status_code=status,
                            headers={"Retry-After": "3"} if status in (429, 503) else None)

    @app.get("/limits")
    def server_limits():
        from .fetch import policy

        return {**call_limits.describe(), "max_pixels": session.limits.max_pixels,
                "max_dimension": session.limits.max_dimension, "network": policy()}

    @app.get("/jobs")
    def job_list():
        return {"jobs": [jobs.summary(job) for job in jobs.recent()[:20]], "limits": call_limits.describe()}

    async def finished(ident, wait):
        job = jobs.get(ident)
        if wait and not job["future"].done():
            try:
                await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(job["future"])), min(float(wait), 50))
            except Exception:  # noqa: BLE001 - Timed out, or failed: the summary says which.
                pass
        return job

    @app.get("/jobs/{ident}")
    async def job_status(ident: str, wait: float = 0):
        return jobs.summary(await finished(ident, wait))

    @app.get("/jobs/{ident}/result")
    async def job_result(ident: str, wait: float = 0):
        """What the original call would have answered: its file, JSON or error."""
        job = await finished(ident, wait)
        if not job["future"].done():
            return JSONResponse(jobs.summary(job), status_code=409, headers={"Retry-After": "3"})
        return job["future"].result()  # A failure re-raises and the handlers answer as the call would have.

    @app.exception_handler(MemoryError)
    async def out_of_memory(request: Request, exc: MemoryError):
        from .errors import friendly

        return JSONResponse(friendly(exc).as_dict(), status_code=400)

    @app.exception_handler(OSError)
    async def os_error(request: Request, exc: OSError):
        from .errors import friendly

        error = friendly(exc, relative_to=session.workspace)  # Never the absolute path on the server.
        return JSONResponse(error.as_dict(), status_code=404 if error.code == "not_found" else 400)

    @app.get("/view")
    def viewer():
        from fastapi.responses import HTMLResponse
        import base64

        data = Path(__file__).parent / "data"
        html = (data / "view.html").read_text(encoding="utf-8")
        for placeholder, filename in (("__VIXL_FAVICON__", "favicon-dark.svg"),
                                      ("__VIXL_LOGO__", "horizontal-reverse.svg")):
            encoded = base64.b64encode((data / "brand" / filename).read_bytes()).decode("ascii")
            html = html.replace(placeholder, "data:image/svg+xml;base64," + encoded)
        return HTMLResponse(html, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    @app.get("/review")
    def review():
        from .review import node_summary, notes
        with session.project() as project:
            history = [{**node, "summary": node_summary(node)} for node in session.history()["nodes"]]
            return mark({"head": project.head, "layers": project.inspect()["layers"],
                         "history": history, **notes(session.path)})

    @app.get("/notes")
    def review_notes():
        from .review import notes
        return mark(notes(session.path))

    @app.post("/notes")
    def add_note(body: dict):
        from .review import notes
        return notes(session.path, "add", text=body.get("text"))

    @app.post("/notes/{note_id}/resolve")
    def resolve_note(note_id: str):
        from .review import notes
        return notes(session.path, "resolve", note_id=note_id)

    @app.get("/schema")
    def schema():
        from .schema import operation_schema

        return operation_schema()

    @app.get("/workflow/schema")
    def workflow_schema():
        from .workflows import describe
        return describe()

    @app.post("/workflow/{action}")
    @limited
    def workflow(action: str, body: dict):
        from .workflows import dispatch
        # REST remains scoped to its active project. Other document/library/job I/O is MCP/CLI only.
        from .interface_capabilities import REST_WORKFLOWS
        require(action in REST_WORKFLOWS,
                "This workflow needs a workspace CLI/MCP session", "forbidden")
        return dispatch(session, action, body)

    @app.get("/resources/{kind}")
    def resources_list(kind: str):
        from .resources import catalog, service_workspace

        # The workspace's library (.vixl-resources.json), never the user-global one: see service_workspace.
        return {"names": sorted(catalog(kind, workspace=service_workspace(session)))}

    @app.get("/resources/{kind}/{name}")
    def resource_get(kind: str, name: str):
        from .resources import get, service_workspace

        return {"name": name, "value": get(kind, name, workspace=service_workspace(session))}

    @app.post("/resources/{kind}/{name}")
    def resource_add(kind: str, name: str, body: dict):
        from .resources import register, service_workspace

        return register(kind, name, body.get("value"), workspace=service_workspace(session))

    @app.post("/export")
    @limited
    def export_document(body: dict, dry_run: bool = False):
        known_fields(body, EXPORT_FIELDS | {"dry_run"}, "export")
        fmt = body.get("format", "PNG").upper()
        media = EXPORT_MEDIA
        require(fmt in media, "Unsupported export format")
        body = dict(body)
        if "icc_profile_base64" in body:
            from .io_policy import decode_upload

            body["icc_profile"] = decode_upload(body.pop("icc_profile_base64"), 16 * 1024 * 1024)
        with session.project() as project:
            if dry_run or body.get("dry_run"):
                from .call_limits import quote

                return quote(project, fmt, body, call_limits)
            check_export(call_limits, project, fmt, body)
            report = {}
            data = project.export(report=report, **body)
            return Response(data, media_type=media[fmt],
                            headers={"X-Vixl-Last-Check": json.dumps(report["last_check"])} if "last_check" in report else {})

    @app.get("/sizes")
    def size_catalog(category: str | None = None, search: str | None = None):
        from .sizes import catalog

        return catalog(category, search)

    @app.get("/layouts")
    def layout_catalog():
        from .layouts import catalog

        return catalog()

    @app.get("/guide")
    def guide(brief: str | None = None):
        from .briefs import guide as make_guide

        return make_guide(brief)

    @app.get("/styles")
    def style_catalog(query: str | None = None, name: str | None = None):
        from . import styles

        own = styles.workspace_styles(session.workspace)
        return styles.describe(name, own) if name else styles.listing(query, own)

    @app.get("/looks")
    def look_catalog():
        from .looks import catalog

        return {"looks": catalog()}

    @app.get("/typefaces")
    def typeface_catalog(category: str | None = None, role: str | None = None, mood: str | None = None):
        from .typefaces import list_fonts

        return list_fonts(category, role, mood)

    @app.get("/typefaces/installed")
    def typeface_installed(query: str | None = None, limit: int = 200, styles: bool = False):
        """Fonts installed on the server (its own font folders; no client path), usable as text fonts by name."""
        from .system_fonts import families

        return families(query, limit=max(1, min(limit, 2000)), compact=styles, paths=False)

    @app.get("/typefaces/pairings")
    def typeface_pairings(mood: str | None = None, best_for: str | None = None, family: str | None = None):
        from .typefaces import list_pairings

        return list_pairings(mood, best_for, family)

    @app.post("/typefaces/pair")
    def typeface_pair(body: dict):
        from .typefaces import pair_fonts, pair_workspace

        if body.get("scope") == "workspace":
            return pair_workspace(session.workspace, body.get("pairing", "random"), seed=body.get("seed"), mood=body.get("mood"), best_for=body.get("best_for"))
        require(body.get("scope", "document") == "document", "scope must be document or workspace", field="scope")
        with session.project(write=True) as project:
            return pair_fonts(project, body.get("pairing", "random"), seed=body.get("seed"), mood=body.get("mood"),
                              best_for=body.get("best_for"), body_italic=True)

    @app.post("/typefaces/install")
    def typeface_install(body: dict):
        from .typefaces import install_font, install_workspace

        require(isinstance(body.get("family"), str), "family is required", field="family")
        if body.get("scope") == "workspace":
            return install_workspace(session.workspace, body["family"], body.get("weight", 400), body.get("italic", False), body.get("name"), body.get("role"))
        require(body.get("scope", "document") == "document", "scope must be document or workspace", field="scope")
        with session.project(write=True) as project:
            return install_font(project, body["family"], body.get("weight", 400), body.get("italic", False), body.get("name"),
                                body.get("role"), body_italic=True)

    @app.get("/roll")
    def design_roll(purpose: str | None = None, mood: str | None = None, seed: int | None = None):
        from .typefaces import roll_document

        with session.project() as project:
            return roll_document(project, seed=seed, purpose=purpose, mood=mood)

    @app.get("/brushes")
    def brush_catalog():
        from .brushes import catalog

        return catalog()

    @app.post("/color")
    def color_tools(body: dict):
        from .feature_cli import color_command

        action = body.get("action", "info")
        colors = body.get("colors", [])
        require(isinstance(colors, list) and 0 < len(colors) <= 16, "colors must be a list of 1–16 values")
        args = [action, *map(str, colors)]
        for key in ("to", "scheme", "count", "amount", "space"):
            if key in body:
                args += ["--" + key, str(body[key])]
        result = color_command(args)
        return result if isinstance(result, dict) else {"results": result}

    @app.get("/timeline")
    def timeline():
        from .timeline import inspect_timeline

        with session.project() as p:
            return inspect_timeline(p)

    @app.get("/timeline/frame")
    @limited
    def timeline_frame(time: str = "0", max_width: int = 1024, max_height: int = 1024):
        from .mcp_tools import preview

        value = float(time) if time.replace(".", "", 1).isdigit() else time
        return Response(preview(session, None, max_width, max_height, 4_194_304, time=value), media_type="image/png")

    @app.post("/timeline/export")
    @limited
    def timeline_export(body: dict):
        import tempfile

        from .timeline import export_timeline

        allowed = {"format", "fps", "scale", "start", "end", "background", "columns", "quality", "colors", "dither", "max_bytes", "poster", "sample_rate", "target_bytes", "preset", "strict"}
        require(set(body) <= allowed, f"Timeline export accepts {sorted(allowed)}", field="body")
        fmt = body.get("format", "gif")
        suffix = {"gif": ".gif", "apng": ".png", "webp": ".webp", "sheet": ".png", "frames": ".zip", "mp4": ".mp4", "webm": ".webm",
                  "json": ".json", "lottie": ".lottie", "tgs": ".tgs"}
        require(fmt in suffix, "Unsupported timeline format", field="format")
        media = {"gif": "image/gif", "apng": "image/apng", "webp": "image/webp", "sheet": "image/png", "frames": "application/zip", "mp4": "video/mp4", "webm": "video/webm",
                 "json": "application/json", "lottie": "application/zip", "tgs": "application/gzip"}
        with tempfile.TemporaryDirectory(prefix="vixl-timeline-") as staging:
            path = Path(staging) / ("animation" + suffix[fmt])
            with session.project() as p:
                export_timeline(p, path, **body)
            return Response(path.read_bytes(), media_type=media[fmt])

    @app.post("/fonts")
    async def fonts(request: Request, name: str):
        import hashlib
        from .fonts import validate_font

        data = await request.body()

        def register():
            validate_font(data)
            with session.project(write=True) as project:
                asset = f"fonts/{hashlib.sha256(data).hexdigest()}.ttf"
                project.assets[asset] = data
                return project.apply({"type": "font-register", "name": name, "asset": asset}, detail="compact")

        return await run_limited("fonts", register)

    @app.get("/document")
    def document():
        return mark(session.inspect())

    @app.get("/layers")
    def layers():
        # A bare list has no room for the key; the header names the same paths.
        return JSONResponse(session.inspect()["layers"], headers={"X-Vixl-Untrusted": "[].name, [].text"})

    @app.post("/operations")
    @limited
    def operations(body: dict):
        import base64

        result, image = session.apply_reviewed(
            body.get("operations"), bool(body.get("dry_run", False)), body.get("detail", "compact"),
            operations_path=body.get("operations_path"), check=body.get("check"), preview=body.get("preview"),
            suites=body.get("suites"), repair=body.get("repair"),
        )
        from .critique import take_previews

        for entry, png in zip(result.get("check", {}).get("regions", []), take_previews(result)):
            entry["preview_base64"] = base64.b64encode(png).decode()
        if image is not None:
            result["preview_base64"] = base64.b64encode(image).decode()
        return result

    @app.get("/render")
    @limited
    def render():
        from .check_results import delivery

        with session.project() as project:
            report = {}
            delivery(project, report)
        return Response(session.render(), media_type="image/png",
                        headers={"X-Vixl-Last-Check": json.dumps(report["last_check"])} if "last_check" in report else {})

    @app.post("/render")
    @limited
    def render_variables(body: dict):
        from .check_results import delivery

        with session.project() as project:
            report = {}
            delivery(project, report, check_status=body.get("check_status"))
        return Response(
            session.render(body.get("variables"), body.get("artboard"), body.get("comp")),
            media_type="image/png",
            headers={"X-Vixl-Last-Check": json.dumps(report["last_check"])} if "last_check" in report else {},
        )

    def fixed(body):
        # The REST service is bound to one document; it never opens other workspace files.
        require("document" not in body, "This server serves one fixed document", "forbidden", field="document")
        return body

    @app.post("/spacing")
    def spacing(body: dict):
        known_fields(fixed(body), SPACING_FIELDS, "spacing")
        return session.measure_spacing(**body)

    @app.post("/check")
    @limited
    def check(body: dict):
        known_fields(fixed(body), CHECK_FIELDS, "check")
        return mark(session.check(**body))

    @app.post("/preview")
    @limited
    def preview_image(body: dict):
        from .mcp_tools import preview

        options = fixed(body)
        allowed = {"variables", "max_width", "max_height", "max_bytes", "artboard", "comp", "region", "time", "proof", "simulate",
                   "guides", "page", "values", "show_fields", "isolate", "views", "exploded", "rulers", "bounds", "draft"}
        known_fields(options, allowed, "preview")
        return Response(preview(session, **options), media_type="image/png")

    @app.post("/compose")
    @limited
    def compose_piece(body: dict):
        """vixl_apply(create=…) as a dry run: this server serves one fixed document, so it builds, checks and previews the
        piece without saving it (use MCP or the CLI to write it)."""
        import base64
        from .compose import compose

        options = fixed(body)
        require(not options.get("exports") and options.get("dry_run", True) is True
                and not {"path", "operations_path"} & set(options),
                "REST compose is a dry run (no path or exports); use vixl_apply(create=…) or vixl compose to save", "forbidden")
        result, image = compose(session, **{**options, "dry_run": True})
        if image is not None:
            result["preview_base64"] = base64.b64encode(image).decode()
        return result

    @app.post("/compare")
    @limited
    def compare_revisions(body: dict):
        import base64
        import io
        from .checks import compare

        options = fixed(body)
        known_fields(options, {"before", "after", "mode", "isolate"}, "compare")
        with session.project() as p:
            image, summary = compare(
                p,
                options.get("before", "previous"),
                options.get("after", "head"),
                mode=options.get("mode", "side-by-side"),
                isolate=options.get("isolate"),
            )
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        return {**summary, "image_base64": base64.b64encode(stream.getvalue()).decode()}

    @app.get("/pixels/{target}")
    def pixels(target: str):
        with session.project() as p:
            return p.inspect_pixels(target)

    @app.get("/animation")
    def animation():
        with session.project() as p:
            return p.inspect_animation()

    @app.get("/animation/frame/{name}")
    def animation_frame(name: str, scale: float = 1, sampling: str = "nearest"):
        import io

        with session.project() as p:
            image = p.render_frame(name, int(scale) if float(scale).is_integer() else scale, sampling)
            stream = io.BytesIO()
            image.save(stream, format="PNG")
            return Response(stream.getvalue(), media_type="image/png")

    @app.post("/animation/export")
    @limited
    def animation_export(body: dict):
        import tempfile

        from .animation import VIDEO, animation_bytes, export_animation

        allowed = {"format", "scale", "sampling", "colors", "columns", "animation", "quality", "dither", "max_bytes"}
        require(set(body) <= allowed, f"Animation export accepts {sorted(allowed)}", field="body")
        if isinstance(body.get("scale"), float) and body["scale"].is_integer():
            body["scale"] = int(body["scale"])
        fmt = body.get("format", "gif")
        media = {"gif": "image/gif", "apng": "image/apng", "webp": "image/webp", "mp4": "video/mp4", "webm": "video/webm"}
        if fmt in VIDEO:
            with tempfile.TemporaryDirectory(prefix="vixl-animation-") as staging:
                path = Path(staging) / ("animation." + fmt)
                with session.project() as p:
                    export_animation(p, path, **body)
                return Response(path.read_bytes(), media_type=media[fmt])
        with session.project() as p:
            data, _ = animation_bytes(p, **body)
        return Response(data, media_type=media.get(fmt, "image/png"))

    @app.post("/measure")
    def measure(body: dict):
        known_fields(fixed(body), MEASURE_FIELDS, "measure")
        return session.measure(**body)

    @app.post("/validate")
    @limited
    def validation(body: dict):
        return session.validate(body.get("profile"), body.get("rules"))

    @app.get("/history")
    def history():
        return session.history()

    @app.post("/history/{action}")
    def history_action(action: str, body: dict):
        return session.history(action, body.get("ref"), body.get("count", 1), dry_run=bool(body.get("dry_run", False)),
                               fonts=bool(body.get("fonts", True)))

    @app.post("/import")
    async def import_document(request: Request, format: str, name: str = "import", page: str = "1", dpi: int = 144,
                              svg_mode: str = "editable", node_id: str | None = None,
                              rasterize_unsupported: bool = False,
                              font_map: list[str] | None = Query(None),
                              install_fonts: bool | None = None):
        from .imports import import_document as execute_import

        data = await request.body()
        # A figma import's body is a file URL or key; the server's FIGMA_TOKEN reads the file.
        figma = format.lower() == "figma"
        require(figma or page.isdigit(), "page must be a number", field="page")
        options = {"node_id": node_id, "rasterize_unsupported": rasterize_unsupported} if figma else {}
        if font_map or install_fonts is not None:
            require(not figma, "font_map and install_fonts apply to SVG and PDF import", field="font_map")
        if font_map:
            options["font_map"] = parse_font_map(font_map)
        if install_fonts is not None:
            options["install_fonts"] = install_fonts
        def apply_import():
            with session.project(write=True) as project:
                return execute_import(project, data, format, name, int(page) if page.isdigit() else page, dpi,
                                      svg_mode, **options)
        return await run_limited("import_document", apply_import)

    @app.post("/assets")
    async def assets(request: Request, name: str = "image", url: str | None = None, credit: str | None = None,
                     license: str | None = None):
        body = await request.body()
        require(not (url and body), "Send image bytes or a url query parameter, not both", field="url")
        return await run_limited("assets", session.import_image, None if url else body, name, url=url,
                                 credit=credit, license=license)

    @app.post("/ai/{command}")
    @limited
    def ai(command: str, body: dict):
        return session.ai(command, body.get("args", []))

    return app


LOOPBACK = ("127.0.0.1", "localhost", "::1")
# The fields REST ``/export`` and ``vixl host`` export jobs accept, and the media type of each format.
EXPORT_FIELDS = frozenset({
    "format", "quality", "scale", "variables", "background", "artboard", "comp", "sampling", "profile", "svg_policy",
    "svg_document", "color_space", "icc_profile_base64", "intent", "black_generation", "ink_limit", "proof",
    "simulate", "dpi", "icon_sizes", "time", "page", "pages", "pdf_content", "fillable", "values", "fill_mode",
    "tagged", "alpha", "presenter", "strict", "check_status", "psd_text", "dielines",
})
EXPORT_MEDIA = {
    "PNG": "image/png", "JPEG": "image/jpeg", "JPG": "image/jpeg", "SVG": "image/svg+xml", "HTML": "text/html",
    "WEBP": "image/webp", "TIFF": "image/tiff", "AVIF": "image/avif", "PDF": "application/pdf",
    "ICO": "image/x-icon", "PPTX": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "PSD": "image/vnd.adobe.photoshop", "TTF": "font/ttf", "OTF": "font/otf", "WOFF": "font/woff",
    "WOFF2": "font/woff2", "FIGMA": "application/json",
}


def serving_policy(host, token, tls):
    """Refuse a remote bind without a token; warn on stderr when a remote bind sends the token over plain HTTP.
    Returns the uvicorn TLS options."""
    import sys

    require_token(token)
    require(host in LOOPBACK or token, "Non-loopback serving requires VIXL_API_TOKEN", "authentication_required")
    certfile, keyfile = tls or (None, None)
    require(bool(certfile) == bool(keyfile), "Pass both --tls-cert and --tls-key", field="tls")
    if host not in LOOPBACK and not certfile:
        print(f"Serving plain HTTP on {host}; the bearer token is sent in cleartext. Put a TLS reverse proxy in "
              "front, or pass --tls-cert and --tls-key (docs/reference/interfaces.md).", file=sys.stderr)
    return {"ssl_certfile": certfile, "ssl_keyfile": keyfile} if certfile else {}


def serve(path, host="127.0.0.1", port=8765, token=None, limits=None, *, open_browser=False, call_limits=None,
          tls=None):
    """``tls`` is ``(certfile, keyfile)`` to serve HTTPS directly."""
    ssl = serving_policy(host, token, tls)
    try:
        import uvicorn
    except ImportError as exc:
        raise VixlError("missing_dependency", "Install vixl-engine[server]") from exc
    app = create_app(path, token=token, limits=limits, call_limits=call_limits)
    if open_browser:
        import asyncio
        import webbrowser

        scheme = "https" if ssl else "http"

        class ViewerServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                if self.started:
                    local_host = "127.0.0.1" if host == "0.0.0.0" else "::1" if host == "::" else host
                    address = f"[{local_host}]" if ":" in local_host else local_host
                    await asyncio.to_thread(webbrowser.open, f"{scheme}://{address}:{port}/view")

        ViewerServer(uvicorn.Config(app, host=host, port=port, **ssl)).run()
    else:
        uvicorn.run(app, host=host, port=port, **ssl)


def require_document_default():
    """``VIXL_REQUIRE_DOCUMENT=1`` makes every document call name its document (see Session)."""
    import os

    return os.environ.get("VIXL_REQUIRE_DOCUMENT", "").strip().lower() in ("1", "true", "yes", "on")


def mcp_server(path=None, limits=None, *, workspace=None, planner=False, tools="default",
               require_document=None, call_limits=None, allow_screen_capture=None, local=False):
    try:
        from .mcp_tools import build_server, check_sdk
        check_sdk()
        sdk_compat.server_class()
    except ImportError as exc:
        raise VixlError("missing_dependency", "The mcp package is missing; reinstall vixl-engine") from exc

    if require_document is None:
        require_document = require_document_default()
    from .call_limits import CallLimits

    call_limits = call_limits if call_limits is not None else CallLimits.configure()
    session = Session(path, call_limits.apply_to(limits or Limits()), workspace=workspace,
                      require_document=require_document)
    session.call_limits = call_limits
    session.local = bool(local)
    return build_server(session, planner=planner, tools=tools,
                        allow_screen_capture=allow_screen_capture)


MCP_BODY_ENV = "VIXL_MCP_MAX_BODY_BYTES"


def mcp_body_limit(limits, environ=None):
    """Bytes one MCP Streamable HTTP request body may hold: ``VIXL_MCP_MAX_BODY_BYTES``, else room for the largest
    asset a tool takes inline (``data_base64`` of ``limits.max_asset_bytes``) plus 1 MiB of JSON around it."""
    import os

    given = str((os.environ if environ is None else environ).get(MCP_BODY_ENV, "")).strip()
    if given:
        require(given.isdigit() and int(given) > 0, f"{MCP_BODY_ENV} must be a positive whole number of bytes",
                "invalid_input", field="max_body_bytes")
        return int(given)
    return -(-limits.max_asset_bytes * 4 // 3) + 1024 * 1024


def mcp_http_app(server, *, token=None, max_body_bytes=None):
    """SDK Streamable HTTP with the REST bearer-token and same-origin policy, and a request body limit
    (``max_body_bytes``, default ``mcp_body_limit`` of the server's limits) answered 413 before the SDK reads it."""
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from starlette.responses import JSONResponse

    require_token(token)
    failures = Failures()
    if max_body_bytes is None:
        runtime = getattr(server, "vixl_runtime", None)
        max_body_bytes = mcp_body_limit(runtime.session.limits if runtime is not None else Limits())
    # Our guard handles both public, token-protected hosts and loopback DNS rebinding.
    app = sdk_compat.streamable_http_app(server, max_body_bytes)

    async def guard(request, call_next):
        if token:
            refused = authorize(request, token, JSONResponse, failures)
            if refused is not None:
                return refused
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"error": "cross_origin_forbidden"}, status_code=403)
        return await call_next(request)

    # Added first, so it runs inside the guard below: an unauthorized request is refused before its body is read.
    app.add_middleware(BodyLimit, maximum=lambda path: max_body_bytes)
    app.add_middleware(BaseHTTPMiddleware, dispatch=guard)
    if not token:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"])
    return app


def serve_mcp(server, host="127.0.0.1", port=8766, token=None, *, tls=None):
    ssl = serving_policy(host, token, tls)
    import uvicorn
    uvicorn.run(mcp_http_app(server, token=token), host=host, port=port, **ssl)


MIN_TOKEN_LENGTH = 24


def require_token(token):
    """A configured bearer token must be long enough that guessing it is not practical."""
    if token:
        require(len(token) >= MIN_TOKEN_LENGTH, f"VIXL_API_TOKEN must be at least {MIN_TOKEN_LENGTH} characters",
                "authentication_required", field="token",
                suggestions=['Generate one with: python -c "import secrets; print(secrets.token_urlsafe(32))"'])


def token_matches(header, token):
    """Constant-time bearer check on bytes: a non-ASCII header is a mismatch, not an error."""
    return hmac.compare_digest(header.encode("utf-8", "surrogateescape"), ("Bearer " + token).encode("utf-8"))


class Failures:
    """Failed bearer attempts per client address: after ``LIMIT`` failures within ``WINDOW`` seconds the address
    is answered 429 without comparing, until the oldest failure leaves the window. Each REST or MCP HTTP app
    keeps one."""

    LIMIT, WINDOW, MAX_CLIENTS = 20, 60.0, 1024

    def __init__(self):
        self._seen = OrderedDict()  # Client address -> deque of failure times, least recently failed first.
        self._lock = RLock()

    def _recent(self, client, now):
        times = self._seen.get(client)
        while times and now - times[0] > self.WINDOW:
            times.popleft()
        return times

    def retry_after(self, client, now=None):
        """Whole seconds until ``client`` may try again, or 0."""
        import math
        import time

        now = time.monotonic() if now is None else now
        with self._lock:
            times = self._recent(client, now)
            if not times or len(times) < self.LIMIT:
                return 0
            return max(1, math.ceil(self.WINDOW - (now - times[0])))

    def failed(self, client, now=None):
        from collections import deque
        import time

        now = time.monotonic() if now is None else now
        with self._lock:
            times = self._recent(client, now)
            if times is None:
                times = self._seen[client] = deque(maxlen=self.LIMIT)
            self._seen.move_to_end(client)
            times.append(now)
            while len(self._seen) > self.MAX_CLIENTS:
                self._seen.popitem(last=False)


def authorize(request, token, response, failures):
    """None when the request carries the bearer token; otherwise the 401 (or, once throttled, 429) response."""
    client = request.client.host if request.client else "unknown"
    wait = failures.retry_after(client)
    if wait:
        return response({"error": "too_many_attempts", "message": "Too many failed bearer tokens; retry later"},
                        status_code=429, headers={"Retry-After": str(wait)})
    if token_matches(request.headers.get("authorization", ""), token):
        return None
    failures.failed(client)
    return response({"error": "unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})


def route_fields():
    """The body fields REST ``/check``, ``/measure`` and ``/spacing`` accept, from the functions they call."""
    import inspect

    from .checks import check_design
    from .measure import measure
    from .spacing import measure_spacing

    def named(*functions):
        return {name for function in functions for name, parameter in inspect.signature(function).parameters.items()
                if parameter.kind not in (parameter.VAR_KEYWORD, parameter.VAR_POSITIONAL)} - {"self", "project"}

    # ``repairs`` is check_design's internal switch for repair suggestions; vixl_check does not offer it either.
    return named(Project.check, check_design) - {"repairs"}, named(measure), named(measure_spacing)



def parse_font_map(items):
    """``font_map`` query values, each ``SRC=NAME`` or one JSON object, as ``{source family: registered name}``."""
    import json

    mapped = {}
    for item in items:
        if item.lstrip().startswith("{"):
            try:
                loaded = json.loads(item)
            except ValueError as exc:
                raise VixlError("invalid_request", f"font_map is not valid JSON: {exc}", field="font_map") from exc
            require(isinstance(loaded, dict), "font_map JSON must be an object", field="font_map")
            mapped.update(loaded)
            continue
        key, sep, value = item.partition("=")
        require(sep and key.strip() and value.strip(), "Use font_map=SRC=NAME, e.g. font_map=Literata=literata-400",
                field="font_map")
        mapped[key.strip()] = value.strip()
    return mapped


def known_fields(body, allowed, route):
    """Refuse a REST body with fields the route does not read, naming them and the accepted ones."""
    import difflib

    unknown = sorted(set(body) - set(allowed))
    if unknown:
        close = {key: difflib.get_close_matches(key, sorted(allowed), 1, 0.6) for key in unknown}
        hints = [f"{match[0]!r} instead of {key!r}" for key, match in close.items() if match]
        raise VixlError("invalid_operation", f"Unknown {route} field(s) {', '.join(map(repr, unknown))}; accepted: "
                        f"{', '.join(sorted(allowed))}" + (f". Did you mean {', '.join(hints)}?" if hints else ""),
                        field=unknown[0], allowed=sorted(allowed))
