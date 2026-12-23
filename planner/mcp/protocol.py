"""The part of the Model Context Protocol that a server with only tools needs.

MCP over HTTP is JSON-RPC 2.0 sent by POST. This server keeps no session, so every request stands alone and any
gunicorn worker can answer it. A client that starts with the 2026 revision's `server/discover` gets "method not
found" here and falls back to the 2025 handshake (`initialize`).
"""

from . import tools

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18")  # newest first
SERVER_INFO = {"name": "fuel-route-chat", "title": "Fuel Route Planner", "version": "1.0.0"}

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602


class RpcError(Exception):
    """A request the protocol itself refuses. A tool that fails answers with a result instead (see tools.py)."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def error_response(code: int, message: str, request_id=None) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def respond(message, request) -> dict | None:
    """The answer to one JSON-RPC message, or None for a notification, which gets no answer."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error_response(INVALID_REQUEST, "Send one JSON-RPC 2.0 request.")
    if "id" not in message:
        return None
    try:
        result = _call(message["method"], message.get("params") or {}, request)
    except RpcError as exc:
        return error_response(exc.code, exc.message, message["id"])
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def _call(method: str, params, request) -> dict:
    if not isinstance(params, dict):
        raise RpcError(INVALID_PARAMS, "params must be an object.")
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [tool.definition() for tool in tools.TOOLS.values()]}
    if method == "tools/call":
        tool = tools.TOOLS.get(str(params.get("name")))
        if tool is None:
            raise RpcError(INVALID_PARAMS, f"Unknown tool: {params.get('name')}")
        return tool.call(params.get("arguments") or {}, request)
    raise RpcError(METHOD_NOT_FOUND, f"Method not found: {method}")
