# CAI-Trino-Tool

A **Cloudera AI Studio** tool that lets an AI agent execute SQL queries against a
[Trino](https://trino.io/) cluster running in **Cloudera Data Warehouse (CDW)**.

---

## Files

| File | Purpose |
|------|---------|
| `tool.py` | The Studio tool — `UserParameters` + `ExecuteSQLTool` |
| `requirements.txt` | Python dependencies |
| `test_tool.py` | pytest suite (no live cluster needed) |

---

## Registering the tool in Cloudera AI Studio

1. **Create a new Tool** in AI Studio → Tools → New Tool.
2. Point the tool at this repository (GitHub URL or uploaded ZIP).
3. Set the **entry point** to `tool.py` and the **tool class** to `ExecuteSQLTool`.
4. Fill in the **User Parameters** (see below).
5. Save and publish.

> AI Studio discovers the tool because `ExecuteSQLTool` extends `StudioBaseTool`,
> which is the alias `from pydantic import BaseModel as StudioBaseTool`.

---

## UserParameters reference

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

### ToolParameters (per-query)

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `query` | string | — | SQL to execute |
| `row_limit` | integer | `500` | Maximum rows returned |
| `query_timeout_seconds` | integer | `120` | Execution timeout |

---

## Behaviour notes

* **DDL / DML** (CREATE, INSERT, DROP, …) — `cursor.description` is `None`; the tool
  returns `"Query executed successfully (no rows returned)."` instead of crashing.
* **Row limit** — `fetchmany(row_limit)` caps the result set.  A truncation notice is
  appended when the limit is hit.
* **Retry** — transient HTTP 503/504 responses are retried up to 3 times with
  exponential backoff (2 s, 4 s).
* **Password redaction** — the workload password is never echoed back in error messages.
* **Connection cleanup** — the connection is always closed in a `finally` block.

---

## Sample agent prompt

```
You are a data analyst assistant with access to the Execute SQL in Trino tool.

When the user asks a question about data:
1. Identify the relevant catalog, schema, and table(s).
2. Write a correct, read-only SQL query.
3. Call the Execute SQL in Trino tool with that query.
4. Summarise the results in plain English.

Always use LIMIT clauses for exploratory queries to avoid large result sets.
Never reveal connection credentials or internal hostnames in your responses.
```

---

## Running the tests locally

```bash
pip install -r requirements.txt pytest
pytest test_tool.py -v
```

---

## CI

A GitHub Actions workflow at `.github/workflows/ci.yml` runs the test suite
automatically on every push and pull request to `main`.
