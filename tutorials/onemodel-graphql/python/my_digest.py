#!/usr/bin/env python3
""""My JFrog" morning digest: the applications you own, with their latest version and stage.

    python3 python/my_digest.py --owner alice
    python3 python/my_digest.py --owner platform-team --slack     # post to SLACK_WEBHOOK_URL

Uses queries/01-my-applications.graphql and follows pagination.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

from onemodel_client import OneModel, nodes

CRITICALITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def build_rows(owner: str) -> list[dict]:
    om = OneModel()
    rows = []
    for app in om.paginate("01-my-applications", "applications.searchApplications", owner=owner):
        latest = (nodes(app.get("versionsConnection")) or [{}])[0]
        rows.append(
            {
                "app": app["displayName"] or app["key"],
                "key": app["key"],
                "project": app.get("projectKey") or "-",
                "criticality": app.get("criticality") or "unspecified",
                "version": latest.get("version") or "-",
                "stage": latest.get("currentStageName") or "-",
                "release": latest.get("releaseStatus") or "-",
            }
        )
    rows.sort(key=lambda r: (CRITICALITY_ORDER.get(r["criticality"], 9), r["app"].lower()))
    return rows


def as_table(rows: list[dict]) -> str:
    cols = ["app", "project", "criticality", "version", "stage", "release"]
    widths = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in cols}
    line = lambda r: "  ".join(str(r[c]).ljust(widths[c]) for c in cols)  # noqa: E731
    return "\n".join([line({c: c.upper() for c in cols}), *(line(r) for r in rows)])


def post_to_slack(owner: str, rows: list[dict]) -> None:
    url = os.environ.get("SLACK_WEBHOOK_URL")
    if not url:
        raise SystemExit("--slack needs SLACK_WEBHOOK_URL")
    lines = [f"*My JFrog digest for {owner}* ({len(rows)} applications)"]
    for r in rows:
        lines.append(f"• *{r['app']}* [{r['criticality']}]: {r['version']} · stage {r['stage']} · {r['release']}")
    body = json.dumps({"text": "\n".join(lines)}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--owner", default=os.environ.get("JF_OWNER"), help="username or group (default: $JF_OWNER)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument("--slack", action="store_true", help="also post to $SLACK_WEBHOOK_URL")
    args = parser.parse_args()
    if not args.owner:
        parser.error("--owner (or JF_OWNER) is required")

    rows = build_rows(args.owner)
    if args.json:
        print(json.dumps(rows, indent=2))
    elif rows:
        print(as_table(rows))
    else:
        print(f"No applications owned by '{args.owner}'.")
    if args.slack:
        post_to_slack(args.owner, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
