#!/usr/bin/env python
"""
MCP server that bridges to the official Blender MCP socket bridge-server
(add-on "MCP" from blender.org/lab).

Speakes MCP over stdio and forwards requests to the null-byte-delimited
JSON protocol on 127.0.0.1:9876 (see mcp_to_blender_server.py of the add-on).

Register with pi:
    pi mcp add blender -- python C:/Users/beche/Devel/zopf/tools/blender_mcp_server.py
"""

import json
import socket

from mcp.server.fastmcp import FastMCP

HOST = "127.0.0.1"
PORT = 9876
REQUEST_TIMEOUT = 120.0

mcp = FastMCP("blender")


def _send_request(payload: dict) -> dict:
    """Send one JSON request, return the parsed response."""
    with socket.create_connection((HOST, PORT), timeout=10) as sock:
        sock.sendall((json.dumps(payload) + "\x00").encode("utf-8"))
        sock.settimeout(REQUEST_TIMEOUT)
        buf = bytearray()
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
            if b"\x00" in buf:
                break
        raw = bytes(buf).split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        return json.loads(raw)


def _execute(code: str) -> str:
    response = _send_request(
        {"type": "execute", "code": code, "strict_json": True}
    )
    # The bridge returns {"status": "ok"|"error", "result"?, "message"?,
    # "stdout"?, "stderr"?}. Forward everything verbatim to the model.
    return json.dumps(response, indent=2, default=repr)


@mcp.tool()
def execute_code(code: str) -> str:
    """Execute Python code inside the running Blender instance.

    The code runs on Blender's main thread and must set a module-level
    variable `result` to a JSON-serializable dict, e.g.:
        import bpy
        result = {"objects": [o.name for o in bpy.data.objects]}

    Print output is captured and returned as "stdout". Exceptions are
    returned as tracebacks in "message".
    """
    return _execute(code)


@mcp.tool()
def get_scene_info() -> str:
    """Get an overview of the current Blender scene: objects, meshes,
    materials, cameras and scene settings."""
    code = """
import bpy
result = {
    "scene": bpy.context.scene.name,
    "objects": [
        {
            "name": o.name,
            "type": o.type,
            "mesh": o.data.name if o.type == "MESH" else None,
            "location": [round(c, 4) for c in o.location],
            "rotation": [round(c, 4) for c in o.rotation_euler],
            "scale": [round(c, 4) for c in o.scale],
            "parent": o.parent.name if o.parent else None,
        }
        for o in bpy.context.scene.objects
    ],
    "meshes": [m.name for m in bpy.data.meshes],
    "materials": [m.name for m in bpy.data.materials],
}
"""
    return _execute(code)


@mcp.tool()
def viewport_screenshot(filepath: str) -> str:
    """Save a screenshot of the 3D viewport to an image file (PNG).

    Save into C:/Users/beche/Devel/zopf/tmp/ so the agent can view it
    with its read tool. Returns the path or an error message.
    """
    code = (
        "import bpy\n"
        f"result = {{}}\n"
        "try:\n"
        f"    bpy.ops.screen.screenshot(filepath={filepath!r})\n"
        f"    result['saved'] = {filepath!r}\n"
        "except Exception as ex:\n"
        "    result['error'] = str(ex)\n"
    )
    return _execute(code)


if __name__ == "__main__":
    mcp.run()
