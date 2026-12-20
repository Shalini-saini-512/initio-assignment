"""Run the local dashboard or drive the same importer from the shell."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from . import store
from .evaluate import evaluate
from .server import server


def print_json(value):
    print(json.dumps(value, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Crash report categoriser")
    parser.add_argument("--db", type=Path, default=Path("triage.sqlite3"))
    actions = parser.add_subparsers(dest="action")
    actions.add_parser("serve", help="Open the dashboard server").add_argument(
        "--port", type=int, default=8000
    )
    actions.add_parser("import", help="Import files in given order").add_argument(
        "files", type=Path, nargs="+"
    )
    actions.add_parser("status", help="Show a snapshot").add_argument("--week", type=int)
    actions.add_parser("reset", help="Clear the chosen database").add_argument(
        "--yes", action="store_true", required=True
    )
    actions.add_parser("evaluate", help="Score a labelled file without saving it").add_argument(
        "file", type=Path
    )
    args = parser.parse_args()
    try:
        if args.action == "evaluate":
            with args.file.open(encoding="utf-8-sig", errors="replace") as lines:
                return print_json(evaluate(lines))
        if args.action in (None, "serve"):
            with server(args.db, getattr(args, "port", 8000)) as http:
                print(f"Open http://127.0.0.1:{http.server_port}   (Ctrl+C to quit)", flush=True)
                http.serve_forever()
        else:
            with closing(store.connect(args.db)) as db:
                if args.action == "reset":
                    store.reset(db)
                    print("Reset complete.")
                elif args.action == "status":
                    print_json(store.snapshot(db, args.week))
                else:
                    for path in args.files:
                        with path.open(encoding="utf-8-sig", errors="replace") as lines:
                            result = store.ingest(db, path.name, lines)
                        print(
                            json.dumps(
                                {"summary": result, "issues": store.issues(db, result["week"])}
                            ),
                            flush=True,
                        )
    except KeyboardInterrupt:
        print("\nStopped.")
    except (OSError, ValueError, sqlite3.Error, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
