#!/usr/bin/env python3
"""CI release gate: block a deploy unless the application version carries the evidence you require.

    python3 python/release_gate.py --app checkout --version 3.2.0 \\
        --require slsa-provenance-v1 --require test-results \\
        [--stage QA] [--allow-unverified]

One OneModel query (03-release-trust) reads the app version, its stage and the evidence
attached to it. The gate fails (exit 1) when a required predicate is missing or
unverified, or when the version is not at the expected stage.
In GitHub Actions the result is also written to the job summary.

`--require` matches an evidence predicateSlug exactly, or predicateType as a substring
(so "slsa.dev/provenance" works too). List what a version carries with --list.
"""

from __future__ import annotations

import argparse
import os
import sys

from onemodel_client import OneModel, OneModelError, nodes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", required=True, help="AppTrust application key")
    parser.add_argument("--version", required=True, help="application version")
    parser.add_argument("--require", action="append", default=[], help="required predicate (repeatable)")
    parser.add_argument("--stage", help="fail unless the version's current stage is this one")
    parser.add_argument("--allow-unverified", action="store_true", help="accept evidence that is not verified")
    parser.add_argument("--list", action="store_true", help="only list the evidence and exit 0")
    args = parser.parse_args()

    try:
        data = OneModel().run("03-release-trust", applicationKey=args.app, version=args.version)
    except OneModelError as err:
        msg = "not found" if err.not_found else str(err)
        return finish(False, [f"Could not read {args.app} {args.version}: {msg}"])

    av = data["applications"]["getApplicationVersion"]
    if av is None:
        return finish(False, [f"{args.app} {args.version}: application version not found"])

    evidence = nodes((av.get("evidenceSubject") or {}).get("evidenceConnection"))
    if args.list:
        print(f"{args.app} {args.version}  stage={av.get('currentStageName') or '-'}  status={av.get('releaseStatus')}")
        for ev in evidence:
            mark = "verified" if ev.get("verified") else "unverified"
            print(f"  {ev.get('predicateSlug') or '-':30} {mark:10} {ev.get('predicateType')}")
        return 0

    lines, ok = [], True
    stage = av.get("currentStageName") or ""
    if args.stage and stage.lower() != args.stage.lower():
        ok = False
        lines.append(f"❌ stage is '{stage or 'none'}', expected '{args.stage}'")

    for req in args.require:
        matches = [
            ev for ev in evidence
            if ev.get("predicateSlug") == req or req in (ev.get("predicateType") or "")
        ]
        good = [ev for ev in matches if ev.get("verified") or args.allow_unverified]
        if good:
            lines.append(f"✅ {req}: present{'' if good[0].get('verified') else ' (unverified, allowed)'}")
        elif matches:
            ok = False
            lines.append(f"❌ {req}: present but not verified")
        else:
            ok = False
            lines.append(f"❌ {req}: missing")

    header = f"Release gate for {av['application']['displayName'] or args.app} {args.version}"
    return finish(ok, [header, *lines, f"{len(evidence)} evidence record(s) on this version"])


def finish(ok: bool, lines: list[str]) -> int:
    verdict = "PASSED" if ok else "FAILED"
    text = "\n".join(lines + [f"Gate {verdict}"])
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### OneModel release gate\n\n" + "\n".join(f"- {line}" for line in lines))
            fh.write(f"\n\n**Gate {verdict}**\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
