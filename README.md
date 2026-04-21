# CAI-Trino-Tool

A **Cloudera AI Studio** tool that lets an AI agent execute SQL queries against a
[Trino](https://trino.io/) cluster running in **Cloudera Data Warehouse (CDW)**.

---

## Files

| File | Purpose |
|------|---------|
| `tool.py` | The Studio tool — `UserParameters`, `ToolParameters`, `run_tool()` |
| `requirements.txt` | Python dependencies |
| `test_tool.py` | pytest suite (no live cluster needed) |

---

## Registering the tool in Cloudera AI Studio

1. Open **AI Studio → Tool Catalog → New Tool**.
2. Give the tool a name (e.g. *Trino Tool*) and point it at this repository.
3. AI Studio will detect `tool.py` automatically.  The entrypoint is the
   `run_tool(config, args)` function; Studio calls it via the `__main__` block
   using `--user-params` and `--tool-params` JSON arguments.
4. Fill in the **User Parameters** (see table below) — these are stored once
   per tool registration and are never passed by the agent at query time.
5. Save and publish.  The agent will see `ToolParameters` fields as the
   callable interface.

> **How Studio discovers the tool:** it looks for a `UserParameters(BaseModel)`,
> a `ToolParameters(BaseModel)`, a `run_tool(config, args) -> dict` function,
> and an `OUTPUT_KEY` constant in `tool.py`.  Keep all four present.

---

## UserParameters reference

These are set by the administrator when registering the tool.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `host` | string | yes | — | Trino coordinator hostname (e.g. `trino.my-cdw.example.com`) |
| `port` | integer | no | `443` | Coordinator port |
| `http_scheme` | string | no | `https` | `https` or `http` |
| `user` | string | yes | — | Workload / SSO username |
| `password` | string | yes | — | Workload password (stored as a secret in Studio) |
| `catalog` | string | yes | — | Default Trino catalog (e.g. `hive`) |
| `schema` | string | no | `default` | Default schema / database |
| `verify_ssl` | boolean | no | `true` | Verify TLS certificate; set `false` for self-signed certs |

## ToolParameters reference

These are passed by the AI agent on every query call.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | string | yes | — | SQL query to execute |
| `row_limit` | integer | no | `500` | Maximum rows returned |
| `query_timeout_seconds` | integer | no | `120` | Execution timeout in seconds |

---

## Return value

`run_tool` returns a `dict` that Studio serialises as JSON via `OUTPUT_KEY = "tool_output"`:

```json
{
  "columns": ["id", "name"],
  "rows": [[1, "Alice"], [2, "Bob"]],
  "formatted": "Query Results:\nid\tname\n1\tAlice\n2\tBob",
  "truncated": false
}
```

On failure the dict contains a single `"error"` key with a redacted message
(the workload password is never exposed).

DDL / DML statements (no result set) return:
```json
{
  "columns": [], "rows": [], "truncated": false,
  "formatted": "Query executed successfully (no rows returned)."
}
```

---

## Behaviour notes

* **Retry** — transient HTTP 503/504 responses are retried up to 3 times with
  exponential backoff (2 s, 4 s).  Non-retryable errors fail immediately.
* **Row limit** — `fetchmany(row_limit)` caps the result set.  `truncated: true`
  and a notice are added when the limit is hit.
* **Password redaction** — the workload password is scrubbed from all error strings.
* **Connection cleanup** — the connection is always closed in a `finally` block.

---

## Sample agent prompt

```
You are a data analyst assistant with access to the Trino Tool.

When the user asks a question about data:
1. Identify the relevant catalog, schema, and table(s) — use SHOW SCHEMAS or
   SHOW TABLES if needed.
2. Write a correct, read-only SQL query.  Always add a LIMIT clause for
   exploratory queries to avoid large result sets.
3. Call the Trino Tool with that query.
4. Summarise the results in plain English.

Never reveal connection credentials or internal hostnames in your responses.
If a query fails, explain the error and suggest a corrected query.
```

---

## Running the tests locally

```bash
pip install -r requirements.txt pytest
pytest test_tool.py -v
```

---

## CI

A GitHub Actions workflow at `.github/workflows/ci.yml` runs the full test suite
automatically on every push and pull request to `main`, across Python 3.10, 3.11,
and 3.12.
