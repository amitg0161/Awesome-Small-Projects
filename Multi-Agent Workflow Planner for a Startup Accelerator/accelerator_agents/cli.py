"""Command-line demo for the startup accelerator agent workflow."""

from __future__ import annotations

import argparse
import json
from typing import Any

from .workflow import AcceleratorWorkflow


def _print_result(result: dict[str, Any]) -> None:
    print("Pitch deck outline: {} ({})".format(result["startup_domain"], result["region"]))
    for slide in result["outline"]:
        print("\n{}. {}".format(slide["slide"], slide["title"]))
        for bullet in slide["bullets"]:
            print("   - {}".format(bullet))

    print("\nAgent interaction trace:")
    for index, event in enumerate(result["trace"], start=1):
        print("{}. [{} / {}] {}".format(index, event["agent"], event["event"], event["summary"]))
    print("\nStructured trace saved to: {}".format(result["trace_path"]))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a startup pitch outline with a LangGraph multi-agent workflow."
    )
    parser.add_argument("domain", help="Startup domain or industry, e.g. healthtech")
    parser.add_argument("--region", default="United States", help="Founder/program jurisdiction")
    parser.add_argument(
        "--trace-file",
        default="workflow_trace.jsonl",
        help="Append structured agent events to this JSONL file",
    )
    parser.add_argument("--json", action="store_true", help="Print the complete workflow result as JSON")
    args = parser.parse_args()

    result = AcceleratorWorkflow(trace_path=args.trace_file).run(args.domain, args.region)
    result["trace_path"] = args.trace_file
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        _print_result(result)


if __name__ == "__main__":
    main()
