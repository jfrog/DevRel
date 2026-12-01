#!/usr/bin/env python3
"""Zero-day triage: "a CVE just dropped - do we store affected versions, and which apps use them?"

    # one CVE
    python3 python/zero_day_triage.py --cve CVE-2021-23337

    # sweep: critical CVEs with a known exploit published in the last 7 days
    python3 python/zero_day_triage.py --days 7 --severity CRITICAL --known-exploit

Four OneModel domains in one flow:
  1. publicSecurityInfo  - which public packages does the CVE affect?      (14-cve-affected-packages)
  2. storedPackages      - which versions of those packages do we store?    (09-package-version-locations)
  3. publicSecurityInfo  - which of *our* versions are vulnerable? fixes?   (13-am-i-affected)
  4. applications        - which AppTrust applications are bound to them?   (06-apps-using-package)
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict

from onemodel_client import OneModel, OneModelError, iso_days_ago, nodes

MAX_PACKAGES_PER_CVE = 25
MAX_STORED_VERSIONS = 200


def affected_packages(om: OneModel, args) -> dict[str, set[tuple[str, str]]]:
    """CVE name -> {(type, name)} of public packages it affects."""
    data = om.run(
        "14-cve-affected-packages",
        cve=args.cve,
        ecosystem=args.ecosystem,
        severity=args.severity,
        knownExploit=True if args.known_exploit else None,
        publishedAfter=iso_days_ago(args.days) if args.days else None,
        first=args.limit,
    )
    found: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for vuln in nodes(data["publicSecurityInfo"]["searchVulnerabilities"]):
        conn = vuln["publicPackageInfo"]["vulnerablePublicPackagesConnection"]
        for item in nodes(conn):
            pkg = item["publicPackageVersion"]["publicPackage"]
            found[vuln["name"]].add((pkg["type"], pkg["name"]))
    return found


def stored_versions(om: OneModel, pkg_type: str, name: str) -> list[dict]:
    """Versions of a package that exist in your Artifactory, with their repositories."""
    out = []
    for version in om.paginate("09-package-version-locations", "storedPackages.searchPackageVersions",
                               page_size=50, name=name, type=pkg_type):
        repos = [loc["repositoryKey"] for loc in nodes(version.get("locationsConnection"))]
        out.append({"version": version["version"], "repositories": repos})
        if len(out) >= MAX_STORED_VERSIONS:
            break
    return out


def vulnerable_subset(om: OneModel, cve: str, candidates: list[dict]) -> dict[tuple[str, str, str], list[str]]:
    """(type, name, version) -> fix versions, for candidates the CVE affects."""
    hits: dict[tuple[str, str, str], list[str]] = {}
    for i in range(0, len(candidates), 100):
        data = om.run("13-am-i-affected", cve=cve, candidates=candidates[i:i + 100])
        for record in nodes(data["publicSecurityInfo"]["searchVulnerabilities"]):
            conn = record["publicPackageInfo"]["vulnerablePublicPackagesConnection"]
            for item in nodes(conn):
                ppv = item["publicPackageVersion"]
                key = (ppv["publicPackage"]["type"], ppv["publicPackage"]["name"], ppv["version"])
                hits[key] = [f["version"] for f in nodes(item.get("fixVersionsConnection"))]
    return hits


def bound_applications(om: OneModel, keys: list[tuple[str, str, str]]) -> dict[tuple[str, str, str], list[dict]]:
    apps: dict[tuple[str, str, str], list[dict]] = {}
    for i in range(0, len(keys), 50):
        chunk = [{"type": t, "name": n, "version": v} for t, n, v in keys[i:i + 50]]
        data = om.run("06-apps-using-package", packages=chunk)
        for result in data["applications"]["getApplicationsByPackageVersionBindings"]:
            p = result["package"]
            apps[(p["type"], p["name"], p["version"])] = result.get("applications") or []
    return apps


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cve", help="a single CVE, e.g. CVE-2021-23337")
    parser.add_argument("--severity", choices=["CRITICAL", "HIGH", "MEDIUM", "LOW"], help="sweep filter")
    parser.add_argument("--known-exploit", action="store_true", help="only CVEs with a known exploit (CISA KEV)")
    parser.add_argument("--ecosystem", default="generic",
                        help='Catalog ecosystem (default "generic" = npm/maven/pypi/go/...; or debian, redhat, ...)')
    parser.add_argument("--days", type=int, help="only CVEs published in the last N days")
    parser.add_argument("--limit", type=int, default=20, help="max vulnerability records to scan (default 20)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args()
    if not (args.cve or args.severity or args.known_exploit or args.days):
        parser.error("give --cve, or a sweep filter (--severity / --known-exploit / --days)")

    om = OneModel()
    report = []
    try:
        for cve, packages in affected_packages(om, args).items():
            for pkg_type, name in sorted(packages)[:MAX_PACKAGES_PER_CVE]:
                ours = stored_versions(om, pkg_type, name)
                if not ours:
                    continue
                candidates = [{"type": pkg_type, "name": name, "version": v["version"]} for v in ours]
                hits = vulnerable_subset(om, cve, candidates)
                if not hits:
                    continue
                apps = bound_applications(om, list(hits))
                repos = {v["version"]: v["repositories"] for v in ours}
                for (t, n, v), fixes in sorted(hits.items()):
                    report.append({
                        "cve": cve, "type": t, "package": n, "version": v,
                        "fixVersions": fixes, "repositories": repos.get(v, []),
                        "applications": [a["key"] for a in apps.get((t, n, v), [])],
                    })
    except OneModelError as err:
        print(f"OneModel error: {err}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    elif not report:
        print("No stored package versions are affected.")
    else:
        for r in report:
            apps = ", ".join(r["applications"]) or "no bound applications"
            fix = ", ".join(r["fixVersions"]) or "no fix listed"
            print(f"{r['cve']}  {r['type']}:{r['package']}@{r['version']}  fix: {fix}")
            print(f"    stored in: {', '.join(r['repositories'])}")
            print(f"    used by:   {apps}")
    return 2 if report else 0


if __name__ == "__main__":
    sys.exit(main())
