# Let an agent ask the platform

OneModel's schema describes itself: every type, field and filter has a description,
and introspection is on by default. An AI agent can read that schema, write the
query, run it and explain the answer. You don't need an SDK or a list of field names.

There are three ways to set this up.

## 1. JFrog MCP Server (Claude Code, Cursor, VS Code, any MCP client)

The [JFrog MCP Server](https://docs.jfrog.com/integrations/docs/jfrog-mcp-server)
gives your agent two OneModel tools:

| Tool | What the agent uses it for |
|------|----------------------------|
| `onemodel_graphql_query_introspect` | Read the root `Query` type, or any type by name, as GraphQL SDL |
| `onemodel_graphql_query_execute` | Run a query (with variables) and get JSON back |

Follow the MCP Server docs to connect it, then ask a question in plain English.
A typical run: introspect `Query` → introspect the filter input it needs
(for example `ApplicationWhereInput`) → execute → answer, with the query it used.

## 2. Ask AI in the JFrog Platform

The [JFrog AI Assistant](https://docs.jfrog.com/setup/docs/jfrog-ai-assistant) can answer
the same questions from inside the platform UI. It explores the schema, runs a read-only
query, and returns the answer together with the GraphQL it ran.

## 3. Bring your own agent

Any agent that can run a shell command can use [`bin/onemodel`](../bin/onemodel).
Drop [`AGENTS.md`](AGENTS.md) into your project (or paste it into `CLAUDE.md` or your
system prompt). It tells the agent how to discover the schema, the query rules, and
the gotchas listed below.

## Prompts to try

Start with your own things:

- *What applications do I own in JFrog? Show each one's latest version and stage.*
- *Which of my applications are high or critical criticality but still experimental?*
- *Which npm packages were added to Artifactory this week?*

Security:

- *Were any CRITICAL CVEs with a known exploit published in the last 7 days? Do we store any affected versions?*
- *Is lodash 4.17.20 safe to use? Give me CVEs, the license and a fixed version.*
- *Which applications are bound to log4j-core 2.14.1?*

Releases and audit:

- *Is checkout 3.2.0 ready for production? Which evidence does it have, and is it verified?*
- *A file with SHA-256 `<hash>` was flagged. Which application versions ship it?*
- *Build an audit summary for release bundle `checkout-release` 3.2.0: artifacts, source builds, evidence.*

Add this to any prompt so you can reuse the result: *"Show me the GraphQL you used."*

## Keep it safe

- Give the agent a **read-only, least-privilege token**. OneModel returns only what that
  token is allowed to see, so the agent's view is your view.
- Keep tokens in the environment or `.env`, never in prompts or committed files.
- Save the queries the agent writes into `queries/`, so the next run is a script and not
  a conversation.
