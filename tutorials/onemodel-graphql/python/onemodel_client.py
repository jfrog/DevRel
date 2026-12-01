"""A tiny, dependency-free client for JFrog OneModel GraphQL.

Standard library only (Python 3.9+), so you can copy this one file into any
script, CI job or agent tool.

    from onemodel_client import OneModel

    om = OneModel()                       # reads JF_URL / JF_ACCESS_TOKEN (env or .env)
    data = om.run("02-package-risk", type="npm", name="lodash", version="4.17.20")

    for app in om.paginate("01-my-applications", "applications.searchApplications", owner="alice"):
        print(app["key"])

It also works as a CLI:

    python3 python/onemodel_client.py queries/02-package-risk.graphql variables/02-package-risk.json
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
QUERIES_DIR = ROOT / "queries"
ENDPOINT_PATH = "/onemodel/api/v1/graphql"


class OneModelError(RuntimeError):
    """Raised when the response carries GraphQL errors (OneModel returns HTTP 200 for those)."""

    def __init__(self, errors: list[dict], data: Any = None):
        self.errors = errors
        self.data = data
        codes = {e.get("extensions", {}).get("code") for e in errors} - {None}
        msg = "; ".join(e.get("message", "unknown error") for e in errors)
        super().__init__(f"{msg} {sorted(codes) if codes else ''}".strip())

    @property
    def not_found(self) -> bool:
        return any(e.get("extensions", {}).get("code") == "NOT_FOUND" for e in self.errors)


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load KEY=VALUE lines from .env without overriding variables already set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def iso_days_ago(days: int) -> str:
    """OneModel Date scalar as the Catalog expects it: UTC with milliseconds."""
    ts = datetime.now(timezone.utc) - timedelta(days=days)
    return ts.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class OneModel:
    def __init__(self, url: str | None = None, token: str | None = None, timeout: int = 60):
        load_dotenv()
        self.url = (url or os.environ.get("JF_URL", "")).rstrip("/")
        self.token = token or os.environ.get("JF_ACCESS_TOKEN", "")
        if not self.url or not self.token:
            raise SystemExit("Set JF_URL and JF_ACCESS_TOKEN (environment or .env). See .env.example.")
        self.timeout = timeout

    # -- core -----------------------------------------------------------------
    def query(self, query: str, variables: dict | None = None) -> dict:
        """POST a query; return `data` or raise OneModelError."""
        body = json.dumps({"query": query, "variables": variables or {}}).encode()
        req = urllib.request.Request(
            self.url + ENDPOINT_PATH,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as err:  # 401/403 etc.
            detail = err.read().decode(errors="replace")[:500]
            raise SystemExit(f"HTTP {err.code} from OneModel: {detail}") from None

        if payload.get("errors"):
            raise OneModelError(payload["errors"], payload.get("data"))
        return payload["data"]

    def run(self, query_name: str, /, **variables: Any) -> dict:
        """Run a query from queries/<query_name>.graphql (the .graphql suffix is optional).

        Variables set to None are dropped, so optional filters can be passed straight through.
        """
        return self.query(load_query(query_name), {k: v for k, v in variables.items() if v is not None})

    def paginate(self, query_name: str, connection_path: str, /, page_size: int = 50,
                 **variables: Any) -> Iterator[dict]:
        """Yield every node of a Relay connection, following pageInfo.endCursor.

        connection_path is the dotted path to the connection in `data`,
        e.g. "applications.searchApplications". The query must declare
        $first and $after and select pageInfo { hasNextPage endCursor }.
        """
        after = None
        while True:
            data = self.run(query_name, first=page_size, after=after, **variables)
            conn = dig(data, connection_path)
            for edge in conn.get("edges") or []:
                yield edge["node"]
            page = conn.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                return
            after = page["endCursor"]


# -- helpers ------------------------------------------------------------------
def load_query(name: str) -> str:
    path = Path(name)
    if not path.suffix:
        path = path.with_suffix(".graphql")
    if not path.is_absolute() and not path.exists():
        path = QUERIES_DIR / path.name
    return path.read_text()


def dig(data: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        data = (data or {}).get(part)
    return data


def nodes(connection: dict | None) -> list[dict]:
    return [e["node"] for e in (connection or {}).get("edges") or []]


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    variables: dict = {}
    if len(argv) > 2:
        arg = argv[2]
        variables = json.loads(Path(arg).read_text() if Path(arg).exists() else arg)
    try:
        data = OneModel().query(load_query(argv[1]), variables)
    except OneModelError as err:
        print(json.dumps(err.errors, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
