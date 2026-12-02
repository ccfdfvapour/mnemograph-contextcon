"""Single-process production demo: build frontend first, then python run.py --demo."""
import argparse
from pathlib import Path

import uvicorn

from backend.demo import seed_demo
from backend.main import create_app
from backend.memory import MemoryEngine


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="MnemoGraph local memory workbench + REST + MCP")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=root / "backend" / "data" / "mnemo.db")
    parser.add_argument("--demo", action="store_true", help="Load demo namespace if empty; never overwrite existing memories")
    args = parser.parse_args()
    if args.demo:
        engine = MemoryEngine(args.db)
        try:
            print(seed_demo(engine))
        finally:
            engine.close()
    uvicorn.run(create_app(args.db), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
