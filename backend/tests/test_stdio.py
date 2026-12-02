import json
import subprocess
import sys
from pathlib import Path


def test_stdio_tool_lifecycle_and_persistence(tmp_path):
    def invoke(messages):
        result = subprocess.run([sys.executable, "-m", "backend.stdio", "--db", str(tmp_path / "stdio.db")], input="\n".join(json.dumps(m) for m in messages) + "\n", text=True, capture_output=True, cwd=Path(__file__).resolve().parents[2], timeout=20, check=True)
        assert result.stderr == ""
        return [json.loads(line) for line in result.stdout.splitlines()]
    replies = invoke([
        {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"pytest","version":"1"}}},
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"remember","arguments":{"content":"I live in Kyoto."}}},
        {"jsonrpc":"2.0","id":3,"method":"tools/list"},
    ])
    assert [r["id"] for r in replies] == [1,2,3]
    assert replies[0]["result"]["protocolVersion"] == "2025-03-26"
    assert not replies[1]["result"]["isError"]
    assert len(replies[2]["result"]["tools"]) == 5
    recalled = invoke([{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"recall","arguments":{"query":"live"}}}])
    assert json.loads(recalled[0]["result"]["content"][0]["text"])["results"][0]["object"] == "Kyoto"


def test_stdio_parse_error_does_not_corrupt_following_message(tmp_path):
    result = subprocess.run([sys.executable, "-m", "backend.stdio", "--db", str(tmp_path / "stdio.db")], input='{bad\n{"jsonrpc":"2.0","id":1,"method":"ping"}\n', text=True, capture_output=True, timeout=20, check=True)
    messages = [json.loads(line) for line in result.stdout.splitlines()]
    assert messages[0]["error"]["code"] == -32700
    assert messages[1]["result"] == {}
