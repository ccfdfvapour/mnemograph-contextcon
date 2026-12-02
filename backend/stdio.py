"""MCP newline-delimited JSON-RPC adapter for local agent clients.

Example: python -m backend.stdio --db backend/data/mnemo.db
Only protocol messages are written to stdout.
"""
import argparse
import json
import sys
from pathlib import Path

from .mcp import dispatch, rpc_error
from .memory import MemoryEngine
from .meko_adapter import MekoAdapter


def main():
    parser = argparse.ArgumentParser(description="MnemoGraph MCP stdio server")
    parser.add_argument("--db", type=Path, default=Path(__file__).with_name("data") / "mnemo.db")
    args = parser.parse_args()
    engine = MekoAdapter(MemoryEngine(args.db))
    try:
        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except ValueError:
                reply = rpc_error(None, -32700, "Parse error")
            else:
                try:
                    reply = dispatch(engine, message)
                except Exception as exc:
                    print(f"MnemoGraph tool failure: {exc}", file=sys.stderr)
                    reply = rpc_error(message.get("id") if isinstance(message, dict) else None, -32603, "Internal error")
            if reply is not None:
                print(json.dumps(reply, ensure_ascii=True), flush=True)
    finally:
        engine.close()


if __name__ == "__main__":
    main()
