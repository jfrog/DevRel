# JFrog OneModel GraphQL: instructions for coding agents

You can query the JFrog Platform through one GraphQL endpoint (OneModel).

## How to run a query
- Use `bin/onemodel <file.graphql | -> [variables-json]`. It reads JF_URL and JF_ACCESS_TOKEN
  from the environment or `.env`, prints `.data` as JSON, and exits 1 on GraphQL errors.
- Pipe ad-hoc queries on stdin: `echo '<query>' | bin/onemodel - '{"var":"value"}'`.
- Look for a ready-made query in `queries/` first (each file starts with a comment saying
  what it answers).

## Discover before you guess
- Top-level domains: `bin/onemodel queries/00-schema-root.graphql`
- One type's fields and arguments:
  `echo '{ __type(name: "ApplicationWhereInput") { inputFields { name description type { name kind ofType { name } } } } }' | bin/onemodel -`
- Domains: `applications` (AppTrust), `storedPackages` (Artifactory), `evidence`,
  `releaseBundleVersion`, `publicPackages` / `publicSecurityInfo` (JFrog Catalog), `grid` (Platform Federation).

## Rules
- Anonymous operations only: `{ ... }` or `query ($x: T) { ... }`. Never `query Name { ... }`.
- Always pass values as variables, always set `first`, and select only the fields you need.
- Lists are Relay connections: `edges { node { ... } }` + `pageInfo { hasNextPage endCursor }`;
  pass `after: endCursor` for the next page.
- `search*` returns a list; `get*` returns one item or a NOT_FOUND error.
- Errors arrive with HTTP 200 in an `errors` array (codes NOT_FOUND, ACCESS_DENIED, INVALID_INPUT).

## Gotchas
- `storedPackages.search*` require `where` (use `{}` for "all") and `first` (max 50).
- Stored-package connections have no `totalCount`.
- Catalog severity is an enum: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW` (results print "Critical").
- Dates need milliseconds: `2026-01-31T00:00:00.000Z`.
- `sha256` arguments use the `Sha256` scalar type in variable declarations.
- A CVE has one Catalog record per ecosystem. Language packages (npm, maven, pypi, go...) live under
  `ecosystem: "generic"`; OS packages under debian, redhat, ubuntu... Filter by ecosystem when you
  expand `vulnerablePublicPackagesConnection`, or the query can time out.
- `evidence.searchEvidence` requires `where.hasSubjectWith`.
- `grid.searchMonitoringEntities` needs `entityType` and an admin token on the Main Site.

## Behaviour
- Read-only. Do not run mutations unless the user explicitly asks.
- When you answer, show the GraphQL you ran so the user can save it.
