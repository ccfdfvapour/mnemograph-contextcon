"""Stateless MCP 2025-03-26 JSON-RPC tools transport over HTTP."""
import json

from pydantic import ValidationError

from .memory import MemoryEngine
from .models import Audit, Consolidate, Forget, Recall, Remember

PROTOCOL_VERSION = "2025-03-26"
TOOLS = {
    "remember": (Remember, "Persist an event and optionally consolidate structured facts into the temporal graph."),
    "recall": (Recall, "Hybrid retrieval with evidence, score components and valid/recorded time filters."),
    "forget": (Forget, "Permanently remove an event and its derived indexes and affected graph history."),
    "consolidate": (Consolidate, "Consolidate pending episodic events into functional entity relations."),
    "audit_contradictions": (Audit, "Inspect resolved changes and verify that canonical fact intervals never overlap."),
}


def rpc_error(request_id, code, message, data=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def dispatch(engine: MemoryEngine, message):
    if isinstance(message, list):
        if not message:
            return rpc_error(None, -32600, "Empty batch")
        if any(isinstance(item, dict) and item.get("method") == "initialize" for item in message):
            return rpc_error(None, -32600, "Initialize must not be batched")
        replies = [reply for item in message if (reply := dispatch(engine, item)) is not None]
        return replies or None
    if isinstance(message, dict) and message.get("jsonrpc") == "2.0" and "method" not in message and "id" in message and ("result" in message or "error" in message):
        return None  # Client responses are accepted without a response loop.
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return rpc_error(message.get("id") if isinstance(message, dict) else None, -32600, "Invalid Request")
    request_id = message.get("id")
    if "id" in message and (isinstance(request_id, (dict, list, bool)) or request_id is None):
        return rpc_error(None, -32600, "Request id must be a string or number")
    method = message["method"]
    # Notifications cannot invoke mutating tools, and never get a JSON body.
    if "id" not in message:
        return None
    params = message.get("params", {})
    if not isinstance(params, dict):
        return rpc_error(request_id, -32602, "params must be an object")
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": "MnemoGraph", "version": "1.1.0"}, "instructions": "Meko context layer with an offline temporal projection. All predicates are functional per subject. Specify namespace to isolate agents; use the REST promotion workflow for verified shared knowledge."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": name, "description": description, "inputSchema": model.model_json_schema()} for name, (model, description) in TOOLS.items()]}
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in TOOLS:
            return rpc_error(request_id, -32602, "Unknown tool")
        model = TOOLS[name][0]
        try:
            request = model.model_validate(params.get("arguments", {}))
        except ValidationError as exc:
            return rpc_error(request_id, -32602, "Invalid tool arguments", json.loads(exc.json(include_url=False)))
        try:
            payload = getattr(engine, name)(request)
            result = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        except ValueError as exc:
            result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    else:
        return rpc_error(request_id, -32601, "Method not found")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}
