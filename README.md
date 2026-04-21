# CAI-Trino-Tool

A **Cloudera AI Studio** tool that executes SQL queries against a Trino cluster
running in **Cloudera Data Warehouse (CDW)**.

---

## Repository layout

```
tool.py              # Tool logic — UserParameters, ToolParameters, run_tool()
requirements.txt     # Python dependencies
test_tool.py         # pytest suite (no live cluster required)
.github/
  workflows/
    ci.yml           # GitHub Actions: runs pytest on push / PR to main
```

---

## How AI Studio discovers the tool

Studio looks for four things in `tool.py`:

| Element | Role |
|---------|------|
| `UserParameters(BaseModel)` | Connection config — filled in once at registration time |
| `ToolParameters(BaseModel)` | Per-query arguments — passed by the agent at runtime |
| `run_tool(config, args) -> dict` | Main logic function |
| `OUTPUT_KEY = "tool_output"` | Constant Studio reads to locate the result |

Studio invokes the tool by running:
```
python tool.py --user-params '<json>' --tool-params '<json>'
```
and capturing the line that starts with `tool_output`.

---

## Registering the tool in Cloudera AI Studio

1. Open **AI Studio → Tool Catalog → New Tool**.
2. Name the tool (e.g. *Trino Tool*) and point it at this repository
   (GitHub URL or uploaded ZIP).
3. Studio auto-detects `tool.py`.
4. Fill in the **User Parameters** (see table below).  The password field is
   stored as a secret and is never visible to the agent.
5. Click **Save and Publish**.  The agent will see the `ToolParameters` fields
   as its callable interface.

---

## UserParameters

Set once by the administrator at registration time.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `host` | string | yes | — | Trino coordinator hostname, e.g. `trino.my-cdw.example.com` |
| `port` | integer | no | `443` | Coordinator port |
| `http_scheme` | string | no | `https` | `https` or `http` |
| `user` | string | yes | — | Workload / SSO username |
| `password` | string | yes | — | Workload password (stored as a secret) |
| `catalog` | string | yes | — | Default Trino catalog, e.g. `hive` |
| `schema` | string | no | `default` | Default schema / database |
| `verify_ssl` | boolean | no | `true` | Verify TLS certificate; `false` for self-signed certs |

---

## ToolParameters

Passed by the AI agent on every query call.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `query` | string | yes | — | SQL query to execute |
| `row_limit` | integer | no | `500` | Maximum rows to return |
| `query_timeout_seconds` | integer | no | `120` | Execution timeout in seconds |

---

## Return value

`run_tool` returns a JSON-serialisable `dict`.  Studio prints it prefixed with
`tool_output` so the agent can parse it.

**SELECT — rows returned:**
```json
{
  "columns": ["id", "name"],
  "rows": [[1, "Alice"], [2, "Bob"]],
  "formatted": "Query Results:\nid\tname\n1\tAlice\n2\tBob",
  "truncated": false
}
```

**DDL / DML — no result set:**
```json
{
  "columns": [],
  "rows": [],
  "formatted": "Query executed successfully (no rows returned).",
  "truncated": false
}
```

**Error:**
```json
{
  "error": "Failed to execute query. Error: <redacted message>"
}
```

The workload password is never present in the error string.

---

## Behaviour notes

| Feature | Detail |
|---------|--------|
| **Retry** | HTTP 503/504 are retried up to 3 times with exponential backoff (2 s, 4 s).  All other errors fail immediately. |
| **Row cap** | `fetchmany(row_limit)` limits result size.  `truncated: true` and a notice line are added when the cap is hit. |
| **Password redaction** | The workload password is scrubbed from every error message before it leaves `run_tool`. |
| **Connection cleanup** | Connection is always closed in a `finally` block, even on error. |
| **Timeout** | `query_timeout_seconds` is forwarded as `request_timeout` to the Trino client. |

---

## Sample agent system prompt

```
You are a data analyst assistant with access to the Trino Tool.

When the user asks a question about data:
1. Identify the relevant catalog, schema, and table(s).
   Use SHOW SCHEMAS or SHOW TABLES if you are unsure.
2. Write a correct, read-only SQL query.
   Always include a LIMIT clause on exploratory queries.
3. Call the Trino Tool with the query.
4. Summarise the results in plain English.

Never reveal connection credentials or internal hostnames.
If a query fails, explain the error and suggest a corrected query.
```

---

## Running tests locally

```bash
pip install -r requirements.txt pytest
pytest test_tool.py -v
```

Tests mock `trino.dbapi.connect` — no live cluster needed.  Coverage includes:
success with rows, empty result set, DDL/DML (None description), exception with
password redaction, row-limit truncation, timeout forwarding, 503 retry with
backoff timing, non-retryable error (no retry), connection-always-closed, and
JSON serialisability.

---

## CI

`.github/workflows/ci.yml` runs `pytest test_tool.py -v` on Python 3.10, 3.11,
and 3.12 on every push and pull request to `main`.
