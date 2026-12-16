"""Command-line entry point for a single check-in or a batch of demo profiles."""

import argparse
import json
import logging
import sys

from .agent import AgentError, open_agent
from .fixtures import CLIENT_BY_ID


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--client", choices=CLIENT_BY_ID, default="demo-shift")
    profiles.add_argument("--all", action="store_true", help="Process each demo profile in a single run.")
    parser.add_argument("--sources", choices=("local", "integrations"), default="local")
    parser.add_argument("--feedback", choices=("demo", "openai"), default="demo")
    parser.add_argument("--verbose", action="store_true", help="Log completed stages to stderr.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.ERROR, format="%(levelname)s %(message)s")

    client_ids = CLIENT_BY_ID if args.all else (args.client,)
    reports, errors = [], []
    try:
        with open_agent(args.sources, args.feedback) as agent:
            for client_id in client_ids:
                try:
                    reports.append(agent.run(client_id).model_dump(mode="json"))
                except AgentError as error:
                    errors.append({"client_id": client_id, "stage": error.stage, "detail": str(error)})
    except AgentError as error:
        print(error, file=sys.stderr)
        return 1

    print(json.dumps({"reports": reports, "errors": errors}, indent=2, ensure_ascii=True))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
