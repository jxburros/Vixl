"""The MCP Python SDK, 1.x and 2.x, behind one set of functions.

The 2.x SDK renamed ``FastMCP`` to ``MCPServer``, moved its modules, and changed what a request carries. Everything
Vixl needs from the SDK that differs between the two lines is here, so the rest of the code does not ask which one is
installed.

It is also the only place that reaches past the SDK's public API. Neither line has a setter for the advertised
server version or for the instructions after construction, a public tool registry, a hook around a registered tool's
``run``, or (2.x) a public identity for the connection a request came in on. When an SDK release renames one of those
private attributes, the call fails with ``missing_dependency`` naming the tested range instead of an
``AttributeError`` deep inside a tool call. The ``minimum-versions`` CI job runs the suite against the oldest and the
newest SDK of both lines.
"""

from functools import lru_cache
from importlib import import_module
import inspect
from typing import Any

from .errors import VixlError

TESTED = "mcp>=1.21.1,<3"
# Current SDKs (late 1.x and 2.x) close a Streamable HTTP session after 30 idle minutes by default, and with it goes the
# client's active document and dry-run proposals. A day outlasts a pause in the work and still clears abandoned ones.
SESSION_IDLE_SECONDS = 24 * 60 * 60


@lru_cache(maxsize=None)
def _module(name: str = "") -> Any:
    """``mcp.server.mcpserver`` (2.x) or ``mcp.server.fastmcp`` (1.x), or a submodule both have. ``ImportError`` when
    the SDK is not installed."""
    try:
        return import_module("mcp.server.mcpserver" + name)
    except ModuleNotFoundError as exc:
        # Only the missing package means 1.x; a dependency 2.x could not import is reported as it is.
        if exc.name != "mcp.server.mcpserver":
            raise
        return import_module("mcp.server.fastmcp" + name)


def _private(owner: Any, *names: str) -> Any:
    """The first of ``names`` that ``owner`` has (the SDK lines name some attributes differently)."""
    for name in names:
        if hasattr(owner, name):
            return getattr(owner, name)
    raise VixlError("missing_dependency",
                    f"This version of the mcp SDK has no {type(owner).__name__}.{' or .'.join(names)}; Vixl is tested "
                    f"with {TESTED}: pip install '{TESTED}'", attribute=names[0])


def server_class() -> Any:
    """``MCPServer`` (2.x) or ``FastMCP`` (1.x)."""
    module = _module()
    return module.MCPServer if hasattr(module, "MCPServer") else module.FastMCP


def context_class() -> Any:
    """The annotation that makes the SDK pass a tool its request context."""
    return _module().Context


def tool_error() -> Any:
    """The exception a tool raises to answer with an error result carrying its message."""
    return _module(".exceptions").ToolError


def image(data: bytes, format: str) -> Any:
    """An image in a tool result."""
    return _module().Image(data=data, format=format)


def low_level(server: Any) -> Any:
    """The low-level ``mcp.server.lowlevel.Server`` behind the server."""
    return _private(server, "_lowlevel_server", "_mcp_server")


def set_server_version(server: Any, version: str) -> None:
    """Advertise ``version`` as ``serverInfo.version`` (the SDK reports its own version, or none, otherwise)."""
    low_level(server).version = version


def tool_manager(server: Any) -> Any:
    """The tool registry (``get_tool``, ``list_tools``, ``call_tool``)."""
    return _private(server, "_tool_manager")


def append_instructions(server: Any, text: str) -> None:
    """Add ``text`` to the instructions the server sends in ``initialize``."""
    server_ = low_level(server)
    server_.instructions = (server_.instructions or "") + text


def instructions(server: Any) -> str:
    return str(low_level(server).instructions or "")


def wrap_tool_run(registered: Any, run: Any) -> None:
    """Replace a registered tool's ``run`` coroutine. ``Tool`` is a pydantic model and ``run`` a method, not a field,
    so pydantic's ``__setattr__`` refuses the assignment."""
    _private(registered, "run")
    object.__setattr__(registered, "run", run)


def crash_message(name: str, error: BaseException) -> str | None:
    """The text a client should get when tool ``name`` failed with an exception it did not raise on purpose, or
    ``None`` when ``error`` already says it. 2.x answers only "Error executing tool NAME" to such a failure; 1.x adds
    the exception's message, which an agent needs to work around or report the problem."""
    if type(error).__name__ != "UnexpectedToolError" or error.__cause__ is None:
        return None
    return f"Error executing tool {name}: {error.__cause__}"


def client_identity(ctx: Any) -> tuple[Any, bool]:
    """``(client, lasting)`` for a request: an object that is the same for every request of one client connection, and
    whether the connection outlives the request. Raises ``ValueError`` outside a request.

    1.x keeps one ``ServerSession`` per connection. 2.x builds one per request around the connection, and under
    protocol 2026-07-28, which has no handshake, a new connection per request as well: over stdio those share the
    outgoing channel, over HTTP nothing connects one request to the next."""
    session = ctx.session
    if not hasattr(_module(), "MCPServer"):
        return session, True
    connection = _private(session, "_connection")
    if _private(connection, "has_standalone_channel"):
        return _private(connection, "outbound"), True
    return connection, False


def progress_token(ctx: Any) -> Any:
    """The token of a client that asked for progress notifications on this request, else ``None``."""
    try:
        meta = ctx.request_context.meta
    except (AttributeError, ValueError):
        return None
    if isinstance(meta, dict):  # 2.x
        return meta.get("progress_token")
    return getattr(meta, "progressToken", None)


def streamable_http_app(server: Any, max_body_bytes: int) -> Any:
    """The Starlette app serving ``server`` over Streamable HTTP, without the SDK's own host and origin checks (the
    caller has its own) and accepting bodies of up to ``max_body_bytes``."""
    security = import_module("mcp.server.transport_security").TransportSecuritySettings(
        enable_dns_rebinding_protection=False)
    # The SDK's own limits are far below Vixl's (4 MiB a body). Older releases of both lines lack some of these.
    options = {"transport_security": security, "max_request_body_size": max_body_bytes,
               "session_idle_timeout": SESSION_IDLE_SECONDS}
    accepted = inspect.signature(server.streamable_http_app).parameters
    if "transport_security" in accepted:  # 2.x takes arguments.
        return server.streamable_http_app(**{key: value for key, value in options.items() if key in accepted})
    for key, value in options.items():  # 1.x has settings.
        if key in type(server.settings).model_fields:
            setattr(server.settings, key, value)
    return server.streamable_http_app()


def result_content(result: Any) -> list[Any]:
    """The content blocks ``server.call_tool`` returned: a ``CallToolResult`` in 2.x, the list (or the list and the
    structured result) in 1.x."""
    if isinstance(result, tuple):
        result = result[0]
    return list(getattr(result, "content", result))


def wire(item: Any) -> dict[str, Any]:
    """An SDK object as the client receives it. The Python attribute names differ (``inputSchema`` in 1.x,
    ``input_schema`` in 2.x); the protocol's do not."""
    sent: dict[str, Any] = item.model_dump(mode="json", by_alias=True, exclude_none=True)
    return sent
