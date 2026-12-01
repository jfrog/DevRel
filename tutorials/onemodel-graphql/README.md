# JFrog OneModel GraphQL: one question, one query

Ask the JFrog Platform about **your own** applications, packages, releases and
vulnerabilities through one GraphQL endpoint. Or let an agent ask for you.

This tutorial goes with the *JFrog OneModel GraphQL* video. It contains:

- **A query library**: 15 ready-to-run, schema-checked queries, one per real question ([`queries/`](queries/))
- **A command-line runner**: `bin/onemodel` (curl + jq)
- **A dependency-free Python client** with pagination ([`python/onemodel_client.py`](python/onemodel_client.py))
- **Three use-case scripts**: a morning digest, zero-day triage, and a CI release gate
- **An agent kit**: JFrog MCP Server prompts and an `AGENTS.md` you can drop into any coding agent ([`agent/`](agent/))

No packages to install: everything runs on `curl`, `jq` and the Python standard library.

---

## What is OneModel?

JFrog OneModel is a single GraphQL endpoint for the whole JFrog Platform:

```
POST https://<your-jfrog-url>/onemodel/api/v1/graphql
```

Behind that endpoint is one shared vocabulary. An *application*, a *package version*
or a piece of *evidence* means the same thing in every product. You ask for exactly
the fields you need, and you can cross products in a single request.

| Domain (root field) | What's in it | Product |
|---------------------|--------------|---------|
| `applications` | Applications, versions, stages, promotions, releasables | AppTrust |
| `storedPackages` | Packages, versions, files and repository locations | Artifactory |
| `evidence` | Signed attestations on artifacts, builds, bundles and app versions | Evidence |
| `releaseBundleVersion` | Release Bundle v2 contents, source builds, evidence | Release Lifecycle |
| `publicPackages`, `publicSecurityInfo`, ... | Public package intelligence: CVEs, licenses, OpenSSF, EOL | JFrog Catalog |
| `grid` | Platform Federation topology and sync health | Platform Federation |

Docs: [JFrog OneModel GraphQL](https://docs.jfrog.com/integrations/docs/jfrog-one-model-graphql)

---

## Prerequisites

- A JFrog Platform with **Artifactory 7.104.1 or later** (SaaS or self-managed).
- An **access token**. For cross-product queries, its audience must be `*@*`
  (the default for tokens created in the UI). Results include only what the token can see.
- `curl` and `jq` for `bin/onemodel`; **Python 3.9+** for the scripts.

Some domains need their product or subscription:
- `applications` needs AppTrust.
- `publicPackages` and `publicSecurityInfo` need JFrog Catalog.
- `grid` needs Enterprise+ and an admin token.
- Evidence depends on your subscription tier.

On **self-managed** installations, enable the Stored Packages domain with
`metadata.onemodel.enabled: true` in `system.yaml`.

---

## Quick start

```bash
git clone https://github.com/jfrog/DevRel.git
cd DevRel/tutorials/onemodel-graphql

cp .env.example .env          # set JF_URL and JF_ACCESS_TOKEN

bin/onemodel queries/00-schema-root.graphql                                   # every domain in the graph
bin/onemodel queries/02-package-risk.graphql variables/02-package-risk.json   # is lodash 4.17.20 safe?
bin/onemodel queries/01-my-applications.graphql '{"owner":"<your-username>"}' # what do I own?
```

---

## Tutorial

### Step 1: Explore in the GraphQL Playground

In the JFrog Platform, open **Integrations → GraphQL Playground**. Type `query {` and
press Enter, and autocomplete lists the whole graph. The panel on the right shows every
query, type and field with its description. Paste any file from [`queries/`](queries/)
and its matching JSON from [`variables/`](variables/) to run it.

### Step 2: Your first request from the terminal

OneModel is a plain HTTP POST. You don't need an SDK:

```bash
curl -s -X POST "$JF_URL/onemodel/api/v1/graphql" \
  -H "Authorization: Bearer $JF_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query":"{ publicPackages { getPackageVersion(type: \"npm\", name: \"lodash\", version: \"4.17.20\") { securityInfo { vulnerabilitiesConnection(first: 10) { edges { node { name severity } } } } legalInfo { licenseInfo { expression } } } } }"}' \
  | jq .
```

Two things to know about responses:
- **GraphQL errors still return HTTP 200.** Always check the `errors` array
  (codes: `NOT_FOUND`, `ACCESS_DENIED`, `INVALID_INPUT`).
- **Use anonymous operations**: `{ ... }` or `query ($x: T) { ... }`.

`bin/onemodel` handles both for you. It also keeps your token out of the process list.

### Step 3: Variables and pagination

Every query in the library takes **variables**, so the same file works for anyone:

```graphql
query ($owner: String!, $first: Int = 25, $after: Cursor) {
  applications {
    searchApplications(first: $first, after: $after, where: { hasOwnersWith: { name: $owner } }) {
      pageInfo { hasNextPage endCursor }
      edges { node { key displayName criticality } }
    }
  }
}
```

Lists are **Relay connections**. Read `edges { node }`, then pass `pageInfo.endCursor`
as `after` to get the next page. The Python client does the paging for you:

```python
from onemodel_client import OneModel

om = OneModel()
for app in om.paginate("01-my-applications", "applications.searchApplications", owner="alice"):
    print(app["key"], app["criticality"])
```

### Step 4: Cross products in one query

This query answers "is this release trusted?" in a single request. It goes from the
application (AppTrust) to the version, to what it ships (Artifactory), to the evidence
attached to it (Evidence):

```bash
bin/onemodel queries/03-release-trust.graphql '{"applicationKey":"checkout","version":"3.2.0"}'
```

Without OneModel, that's several REST calls to different services plus your own code
to join the results.

### Step 5: Build your own view

The [`python/`](python/) scripts turn queries into tools:

| Script | What it does | Example |
|--------|--------------|---------|
| [`my_digest.py`](python/my_digest.py) | Applications you own, with latest version and stage. Can post to Slack | `python3 python/my_digest.py --owner alice --slack` |
| [`zero_day_triage.py`](python/zero_day_triage.py) | CVE → affected packages → **versions you store** → fix versions → **applications that use them** | `python3 python/zero_day_triage.py --days 7 --severity CRITICAL --known-exploit` |
| [`release_gate.py`](python/release_gate.py) | Fails CI unless the app version has the evidence you require, verified, at the right stage | `python3 python/release_gate.py --app checkout --version 3.2.0 --require slsa-provenance --stage QA` |

`zero_day_triage.py` chains four domains (Catalog → Stored Packages → Catalog →
AppTrust). It exits with code `2` when it finds affected versions, so you can run it
on a schedule and alert on that exit code.

[`ci/release-gate.github-actions.yml`](ci/release-gate.github-actions.yml) shows the gate in a GitHub Actions workflow.

### Step 6: Hand it to an agent

The schema documents itself, so an AI agent can explore it, write the query and run it
for you. See [`agent/`](agent/) for three ways to set this up:
- the **JFrog MCP Server** (Claude Code, Cursor, VS Code)
- **Ask AI** in the platform
- your own agent, using [`agent/AGENTS.md`](agent/AGENTS.md) and `bin/onemodel`

Then just ask:

> *"What applications do I own, which are high-criticality, and do we store anything
> affected by a critical CVE with a known exploit from this week? Show me the GraphQL you used."*

---

## Query library

| File | Question it answers | Domains |
|------|---------------------|---------|
| [`00-schema-root`](queries/00-schema-root.graphql) | What domains can I query? | introspection |
| [`01-my-applications`](queries/01-my-applications.graphql) | What do I own, and where is each app's latest version? | applications |
| [`02-package-risk`](queries/02-package-risk.graphql) | Should I take this dependency? (CVEs, license, OpenSSF, EOL) | publicPackages |
| [`03-release-trust`](queries/03-release-trust.graphql) | Is this release trusted? (stage, contents, promotions, evidence) | applications + evidence |
| [`04-where-does-this-ship`](queries/04-where-does-this-ship.graphql) | Which app versions contain this SHA-256? | applications |
| [`05-exploited-critical-cves`](queries/05-exploited-critical-cves.graphql) | Newest exploited CVEs, with affected versions and fixes | publicSecurityInfo |
| [`06-apps-using-package`](queries/06-apps-using-package.graphql) | Which apps are bound to this package (version)? | applications |
| [`07-recent-packages`](queries/07-recent-packages.graphql) | What landed in Artifactory recently? | storedPackages |
| [`08-stale-packages`](queries/08-stale-packages.graphql) | What hasn't changed since a given date? | storedPackages |
| [`09-package-version-locations`](queries/09-package-version-locations.graphql) | Which versions do we store, and in which repositories? | storedPackages |
| [`10-release-bundle-audit`](queries/10-release-bundle-audit.graphql) | Audit pack: bundle → artifacts → builds → evidence | releaseBundleVersion + evidence |
| [`11-evidence-in-repository`](queries/11-evidence-in-repository.graphql) | Which evidence is attached to artifacts in a repository? | evidence |
| [`12-federation-failed-syncs`](queries/12-federation-failed-syncs.graphql) | Which entities failed to sync across sites? | grid |
| [`13-am-i-affected`](queries/13-am-i-affected.graphql) | Does this CVE affect the versions we store? | publicSecurityInfo |
| [`14-cve-affected-packages`](queries/14-cve-affected-packages.graphql) | Which packages does a CVE (or this week's zero-days) affect? | publicSecurityInfo |

Each query has an example variables file with the same name in [`variables/`](variables/).

---

## Tips and gotchas

| Topic | What to know |
|-------|--------------|
| Operation names | Use anonymous operations (`{ … }` or `query ($x: T) { … }`). |
| Errors | HTTP 200 with an `errors` array. `get*` queries return `NOT_FOUND` for missing items. |
| Stored packages | `searchPackages` / `searchPackageVersions` require `where` (use `{}` for all) and `first` (max 50). Their connections have no `totalCount`. |
| Dates | Send ISO-8601 UTC with milliseconds: `2026-01-31T00:00:00.000Z`. |
| Severity | Filters take the enum `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`. Results show `Critical`, `High`, … |
| SHA-256 | Declare SHA-256 variables as `Sha256` (for example `$sha256: Sha256!`). |
| CVE records | The Catalog keeps one record per ecosystem. `generic` covers npm, Maven, PyPI, Go and other language packages; OS packages sit under `debian`, `redhat`, and so on. Filter by ecosystem before expanding vulnerable versions. |
| Evidence search | `searchEvidence` requires `where.hasSubjectWith`. |
| Page sizes | AppTrust lists up to 250, Evidence and Release Lifecycle up to 100, Stored Packages up to 50. |
| Federation | `searchMonitoringEntities` needs `entityType` and an admin token on the Main Site. |
| Permissions | Results include only what your token can see. Use a read-only, least-privilege token for scripts and agents. |

---

## Folder structure

```
onemodel-graphql/
├── README.md                 # this tutorial
├── .env.example              # JF_URL, JF_ACCESS_TOKEN, optional JF_OWNER / SLACK_WEBHOOK_URL
├── bin/onemodel              # run any query: bin/onemodel <file|-> [vars]
├── queries/                  # 15 queries, one question each
├── variables/                # example variables for each query
├── python/
│   ├── onemodel_client.py    # stdlib client: query(), run(), paginate()
│   ├── my_digest.py          # "what do I own?" digest (+ Slack)
│   ├── zero_day_triage.py    # CVE → stored versions → applications
│   └── release_gate.py       # evidence-based CI gate
├── ci/
│   └── release-gate.github-actions.yml
└── agent/
    ├── README.md             # MCP Server, Ask AI, prompt library
    └── AGENTS.md             # drop-in instructions for coding agents
```

## Learn more

- [JFrog OneModel GraphQL docs](https://docs.jfrog.com/integrations/docs/jfrog-one-model-graphql), including per-domain references for AppTrust, Catalog, Evidence, Stored Packages, Release Lifecycle and Platform Federation
- [JFrog MCP Server](https://docs.jfrog.com/integrations/docs/jfrog-mcp-server)
- [GraphQL introspection](https://graphql.org/learn/introspection/)
