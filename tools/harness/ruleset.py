"""Render the ruleset for an authorized maintainer to review and apply."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status-app", required=True, type=int)
    args = parser.parse_args()
    if args.status_app <= 0 or args.status_app == 15368:
        parser.error("Provide the dedicated GitHub App ID")
    root = Path(__file__).resolve().parents[2]
    template = (root / ".github/harness/main-ruleset.json").read_text(encoding="utf-8")
    ruleset = json.loads(template.replace('"ECHO_STATUS_APP_ID"', str(args.status_app)))
    print(json.dumps(ruleset, indent=2))


if __name__ == "__main__":
    main()
