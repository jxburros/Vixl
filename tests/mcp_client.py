"""Call a Vixl MCP server from a test with either SDK line: 1.x and 2.x differ in the in-memory client, in what
``server.call_tool`` returns and in attribute names (``isError`` / ``is_error``)."""

from contextlib import asynccontextmanager

from vixl import sdk_compat

SDK2 = hasattr(sdk_compat.server_class(), "version")  # MCPServer has it; FastMCP never did.
ToolError = sdk_compat.tool_error()


@asynccontextmanager
async def connect(server):
    """A ``ClientSession`` connected to ``server`` in memory, over one lasting connection (the initialize handshake)."""
    if SDK2:
        from mcp.client.client import Client

        async with Client(server, mode="legacy") as client:
            yield client.session
    else:
        from mcp.shared.memory import create_connected_server_and_client_session

        async with create_connected_server_and_client_session(sdk_compat.low_level(server)) as session:
            yield session


async def call_tool(server, name, arguments):
    """The content blocks of a direct call, without a client; a failure raises ``ToolError``."""
    return sdk_compat.result_content(await server.call_tool(name, arguments))


def _field(item, camel, snake):
    return getattr(item, snake if SDK2 else camel)


def is_error(result):
    return bool(_field(result, "isError", "is_error"))


def input_schema(tool):
    return _field(tool, "inputSchema", "input_schema")


def mime_type(image):
    return _field(image, "mimeType", "mime_type")
