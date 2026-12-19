"""Terminal view: parse a command and display its result."""

import argparse
import json
from dataclasses import asdict

from vehicle_specs import controller


def main():
    parser = argparse.ArgumentParser(description="Find specifications in the F-150 workshop manual.")
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index", help="Read and index the service manual")
    index.add_argument("--pdf", default="sample-service-Predii.pdf")
    ask = commands.add_parser("ask", help="Ask a specification question")
    ask.add_argument("question")
    args = parser.parse_args()
    try:
        if args.command == "index":
            print(f"Indexed {controller.index(args.pdf)} passages.")
        else:
            print(json.dumps(asdict(controller.ask(args.question)),
                             indent=2, ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
