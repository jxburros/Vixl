"""Exercise the installed, frozen Windows executable through a real MCP stdio client."""

import asyncio
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image


def wire(item):
    """An SDK object under the protocol's names (the Python attribute names differ between mcp 1.x and 2.x)."""
    return item.model_dump(mode="json", by_alias=True)


async def verify(executable, workspace):
    Image.new("RGB", (2400, 1600), "blue").save(workspace / "input photo.jpg")
    env = {**os.environ, "VIXL_NO_UPDATE": "1"}
    # `vixl mcp --tools ai` serves the provider-backed tools beside the shared document tools.
    ai = StdioServerParameters(command=executable, args=["mcp", "--workspace", str(workspace), "--tools", "ai"], env=env)
    async with stdio_client(ai) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert "vixl_ai_remove_background" in tools and "vixl_apply" not in tools

    # A bare `vixl mcp` serves the seven design tools.
    params = StdioServerParameters(command=executable, args=["mcp", "--workspace", str(workspace)], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert "vixl_reference" in tools and "vixl_ai_remove_background" not in tools
            assert "oneOf" not in json.dumps(wire(tools["vixl_apply"])["inputSchema"]["properties"]["operations"])

            async def call(tool, **arguments):
                result = await client.call_tool(tool, arguments)
                assert not wire(result).get("isError"), result
                return result

            await call("vixl_document", action="create", path="new.vixl", width=2400, height=1600)
            await call("vixl_apply", operations=[{"type": "import-image", "path": "input photo.jpg", "name": "photo"}])
            result = await call("vixl_apply", operations=[{"type": "move", "x": 5}])
            assert len(json.dumps(result.model_dump())) < 1500
            result = await call("vixl_render", max_width=512, max_height=512, max_bytes=65536)
            data = base64.b64decode(result.content[0].data)
            assert len(data) <= 65536 and Image.open(BytesIO(data)).width <= 512
            await call("vixl_export", path="exported.png")
            await call("vixl_document", action="create", path="second.vixl", width=16, height=16)
            await call("vixl_document", action="open", path="new.vixl")
            await call("vixl_document", target="photo", document="new.vixl")
            await call("vixl_document", action="create", path="sprite.vixl", width=4, height=4)
            await call(
                "vixl_apply",
                document="sprite.vixl",
                operations=[
                    {"type": "pixel-art", "name": "sprite", "width": 4, "height": 4},
                    {"type": "pixel-draw", "x": 0, "y": 0, "color": "#"},
                    {"type": "frame-save", "name": "idle", "duration": 100},
                    {"type": "pixel-draw", "x": 1, "y": 0, "color": "#"},
                    {"type": "frame-save", "name": "spark", "duration": 200},
                ],
            )
            await call("vixl_check", action="pixels", target="sprite", document="sprite.vixl")
            await call("vixl_render", action="animation", name="idle", document="sprite.vixl")
            await call(
                "vixl_export",
                kind="animation",
                path="sprite.gif",
                format="gif",
                scale=2,
                document="sprite.vixl",
            )
            await call(
                "vixl_export",
                kind="animation",
                path="sprite.png",
                format="sheet",
                scale=2,
                document="sprite.vixl",
            )
            await call(
                "vixl_apply",
                document="sprite.vixl",
                operations=[
                    {"type": "solid", "name": "a", "width": 1, "height": 1},
                    {"type": "solid", "name": "b", "width": 1, "height": 1, "y": 2},
                ],
            )
            await call(
                "vixl_check",
                action="spacing",
                targets=["a", "b"],
                expected=1,
                tolerance=0,
                document="sprite.vixl",
            )
    assert Image.open(workspace / "exported.png").size == (2400, 1600)
    assert Image.open(workspace / "sprite.gif").n_frames == 2
    assert Image.open(workspace / "sprite.png").size == (16, 8)
    assert json.loads((workspace / "sprite.json").read_text())["frames"][1]["duration"] == 200
    print(
        "Installed MCP schemas, document lifecycle, path import, bounded preview and full-size export passed."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="vixl MCP workspace ") as directory:
        asyncio.run(verify(sys.argv[1], Path(directory)))
