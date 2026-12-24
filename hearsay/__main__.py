"""python -m hearsay demo [--live]   or   python -m hearsay serve"""
import argparse
import os
import sys
from pathlib import Path

from .demo import MODES, run
from .gateway import WORDS, IncompleteRecord
from .meko import CLOUD_URL, HostedMeko, MekoError


def load_env(path: Path = Path(".env")) -> None:
    for line in path.read_text().splitlines() if path.exists() else []:
        name, sep, value = line.partition("=")
        if sep and value.strip() and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def main() -> int:
    parser = argparse.ArgumentParser(prog="hearsay", description="Keeps uncertainty honest in patient records.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="run the synthetic patient in the terminal")
    demo.add_argument("--live", action="store_true", help="use your Meko account (uses some of its allowance)")
    demo.add_argument("--datapack", default="hearsay-demo", help="datapack for --live; use a new name for a clean run")
    serve = commands.add_parser("serve", help="open the comparison page")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.command == "serve":
        import uvicorn
        uvicorn.run("hearsay.app:app", host="127.0.0.1", port=args.port)
        return 0
    if not args.live:
        for mode in MODES:
            show(mode, run(mode))
        return 0

    load_env()
    missing = [name for name in ("MEKO_API_KEY", "HEARSAY_SIGNING_KEY") if not os.getenv(name)]
    if missing:
        print(f"Set {' and '.join(missing)} first. The README says how.", file=sys.stderr)
        return 2
    meko = HostedMeko(os.environ["MEKO_API_KEY"], os.getenv("MEKO_URL", CLOUD_URL))
    try:
        show("hearsay", run("hearsay", meko, os.environ["HEARSAY_SIGNING_KEY"], args.datapack))
    except (MekoError, IncompleteRecord) as problem:
        print(problem, file=sys.stderr)
        return 1
    finally:
        print(f"Meko calls: {len(meko.calls)}, of which searches: {meko.calls.count('memory_search')}, "
              f"saved turns: {meko.calls.count('conversation_add_message')}")
    return 0


def show(mode: str, steps: list[dict]) -> None:
    print(f"\n{MODES[mode]}")
    for step in steps:
        said = f"says {WORDS[step['said']]}" if step["said"] else step["outcome"].replace("_", " ")
        print(f"  {step['date']}  {step['agent']:<10} {step['document']:<25} {said:<18} "
              f"record: {WORDS[step['status']]}")
        print(f"              {step['why']}")


if __name__ == "__main__":
    sys.exit(main())
