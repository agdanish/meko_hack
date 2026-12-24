"""python -m hearsay demo | serve | test | site"""
import argparse
import os
import sys
from pathlib import Path

from .demo import MODES, run
from .gateway import WORDS, Gateway
from .meko import CLOUD_URL, HostedMeko
from .reader import read
from .scenario import CLINICIAN


def load_env(path: Path = Path(".env")) -> None:
    for line in path.read_text().splitlines() if path.exists() else []:
        name, sep, value = line.partition("=")
        if sep and value.strip() and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def main() -> int:
    parser = argparse.ArgumentParser(prog="hearsay", description="Keeps uncertainty honest in patient records.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="run the synthetic patient in the terminal")
    serve = commands.add_parser("serve", help="open the web pages and the plug-in for other agents")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="127.0.0.1", help="leave this alone outside a container: there is no login")
    for command in (demo, serve):
        command.add_argument("--live", action="store_true", help="use your Meko account (uses some of its allowance)")
        command.add_argument("--datapack", default="hearsay-demo", help="datapack for --live; use a new name for a clean run")
    test = commands.add_parser("test", help="run the 60 invented cases")
    for command in (demo, serve, test):
        command.add_argument("--reader", choices=("words", "ai"), default="words",
                             help="who reads the notes: the word matcher, or an AI model (costs money)")
    commands.add_parser("attack", help="let an overconfident agent try to bring back a diagnosis that was ruled out")
    site = commands.add_parser("site", help="build the demo that runs in a web page with no server")
    site.add_argument("folder", type=Path, help="a new or empty folder")
    args = parser.parse_args()
    if args.command == "site":
        from .site import build
        build(args.folder)
        return 0

    if args.command == "attack":
        from .attack import attack
        got = attack()
        for step in got["attempts"]:
            print(f"{step['tried']}\n    {step['outcome'].replace('_', ' ')}. The record says {WORDS[step['status']]}. {step['why']}")
        print(f"\nDrug order with Hearsay: {got['order']['outcome'].replace('_', ' ')}. {got['order']['reason']}")
        print(f"Drug order if two agents agree: {got['votes']['outcome'].replace('_', ' ')}. {got['votes']['reason']}")
        return 0
    reader = read
    if getattr(args, "reader", "") == "ai":
        load_env()
        from .ai_reader import AIReader
        reader = AIReader()
    if args.command == "test":
        from .trial import report
        try:
            print(report(reader))
        except RuntimeError as problem:
            print(problem, file=sys.stderr)
            return 1
        return 0

    meko = key = None
    if args.live:
        load_env()
        missing = [name for name in ("MEKO_API_KEY", "HEARSAY_SIGNING_KEY") if not os.getenv(name)]
        if missing:
            print(f"Set {' and '.join(missing)} first. The README says how.", file=sys.stderr)
            return 2
        meko, key = HostedMeko(os.environ["MEKO_API_KEY"], os.getenv("MEKO_URL", CLOUD_URL)), os.environ["HEARSAY_SIGNING_KEY"]
    if args.command == "serve":
        import uvicorn

        from .app import make_app
        uvicorn.run(make_app(Gateway(meko, args.datapack, key, {CLINICIAN}) if meko else None, reader), host=args.host, port=args.port)
        return 0
    try:
        for mode in ("hearsay",) if meko else MODES:
            show(mode, run(mode, meko, key, args.datapack, reader) if meko else run(mode, reader=reader))
    except RuntimeError as problem:
        print(problem, file=sys.stderr)
        return 1
    finally:
        if meko:
            print(f"Meko calls: {len(meko.calls)}, of which searches: {meko.calls.count('context_search')}, "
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
