"""Per-call context for services: which client is calling, which document the call used, and how a
long call reports progress or learns it was cancelled.

A service wrapper (``mcp_runtime.py``) installs a ``CallState`` before running a tool. Worker
threads see the same object (a copied context still points at it), so code deep inside an
operation can call ``progress()`` or ``check_cancelled()`` without every signature carrying a
callback. Without a wrapper (CLI, Python, REST) every helper here is a no-op.
"""

from contextvars import ContextVar
import threading

from .errors import Cancelled

CALL = ContextVar("vixl_call", default=None)
UNKNOWN = ContextVar("vixl_unknown_arguments", default=())  # Tool arguments the client sent that no parameter takes.
# The ``X-Call-Context`` header of the ``vixl host`` request being served: an opaque value of the host application's
# that its AI gateway callbacks echo, so the gateway can attribute the call (``vixl host --provider studio``).
CALL_CONTEXT = ContextVar("call_context_header", default=None)
CALL_CONTEXT_HEADER = "X-Call-Context"
CALL_CONTEXT_MAX = 4096


class CallState:
    """One tool call. ``client`` identifies the MCP connection making it (None outside MCP); ``lasting`` is false
    when that connection ends with the call (stateless MCP over HTTP), so nothing can be remembered for it."""

    def __init__(self, client=None, report=None, lasting=True):
        self.client, self.lasting = client, lasting
        self.report = report
        self.document = None
        self.unknown = UNKNOWN.get()
        self.cancel = threading.Event()
        self.reason = None  # Why ``cancel`` was set, when not by the caller: the message ``check_cancelled`` raises.


def current_client():
    state = CALL.get()
    return state.client if state is not None else None


def client_lasts():
    """Whether the calling client can come back: false for a stateless MCP request."""
    state = CALL.get()
    return state is None or state.lasting


def note_document(path):
    """Record the document this call acted on, so its result can name it."""
    state = CALL.get()
    if state is not None and path is not None:
        state.document = path


def progress(done, total=None, message=None, timing=None):
    """Report ``done`` of ``total`` units of work, and optionally ``timing`` (a dict such as elapsed and
    estimated seconds left); ignored unless a service is listening."""
    state = CALL.get()
    if state is not None and state.report is not None:
        state.report(done, total, message, timing)


def progress_dict(value):
    """Adapter for the ``progress({"done": n, "total": m, "timing": {...}})`` callbacks in timeline and film
    exports."""
    progress(value.get("done", 0), value.get("total"), timing=value.get("timing"))


def cancelled():
    state = CALL.get()
    return state is not None and state.cancel.is_set()


def check_cancelled():
    if cancelled():
        raise Cancelled(CALL.get().reason or "Call cancelled")
