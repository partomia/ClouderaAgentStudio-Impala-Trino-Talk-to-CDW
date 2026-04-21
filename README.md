# CAI-Trino-Tool

A **Cloudera AI Studio** tool that executes SQL queries against a Trino cluster
running in **Cloudera Data Warehouse (CDW)**.

Created by Ravi.

---

## Repository layout

```
tool.py                          # Tool logic — UserParameters, ToolParameters, run_tool()
requirements.txt                 # Python dependencies
test_tool.py                     # pytest suite (no live cluster required)
workflow_template_3w8v4hio.zip   # AI Studio agentic workflow template (see below)
.github/
  workflows/
    ci.yml                       # GitHub Actions: runs pytest on push / PR to main
```

---

## Agentic Workflow Template

`workflow_template_3w8v4hio.zip` is a ready-to-import **Cloudera AI Studio workflow
template** that wires this Trino tool into a multi-agent pipeline.

### Workflow: *Talk to your CDW — Impala and Trino*

| Property | Value |
|----------|-------|
| Process | Hierarchical (manager + specialist agents) |
| Mode | Conversational |
| Manager agent | Data Lakehouse Integration Manager |

### Agents included

| Agent | Role |
|-------|------|
| **Data Lakehouse Integration Manager** | Orchestrator — routes queries to the right specialist agent |
| **Cloudera Data Warehouse Specialist** | Handles Trino SQL execution via this tool |
| **Execute SQL query** | Executes Impala SQL (CDW Query v2 tool) |
| **Analytical DQ Statics** | Statistical data-quality analysis on query results |
| **Get Metadata** | Fetches table / schema metadata from CDW |

### Tools bundled in the template

| Tool | Used by |
|------|---------|
| **Trino Tool** (this repo) | Cloudera Data Warehouse Specialist |
| **CDW Query v2** | Execute SQL query agent (Impala) |
| **CDW Schema v2** | Get Metadata agent |

### How to import the workflow template

1. Open **AI Studio → Workflows → Import Template**.
2. Upload `workflow_template_3w8v4hio.zip`.
3. Studio will create the workflow with all agents and task wired up.
4. Fill in the **User Parameters** for each tool using the reference values below.
5. Click **Publish** and start a conversation.

### go01 Demo Environment — Connection Reference

**Impala Agent (CDW Query v2 / CDW Schema v2 tools)**

| Parameter | Value |
|-----------|-------|
| `workload_user` | `rsingh` |
| `workload_pass` | *(your CDP workload password)* |
| `hive_cai_data_connection_name` | `default-impala-aws` |
| `default_database` | `default` |

**Trino Agent (Trino Tool)**

| Parameter | Value |
|-----------|-------|
| `host` | `default-trino-aws.dw-go01-demo-aws.ylcu-atmi.cloudera.site` |
| `port` | `443` |
| `http_scheme` | `https` |
| `user` | `rsingh` |
| `password` | *(your CDP workload password)* |
| `catalog` | `go01-aw-dl-default` |
| `schema` | `default` |
| `verify_ssl` | `True` |

> CDP workload password is set at **CDP Console → your account icon → Profile → Set Workload Password**.

### Sample conversation starter

```
What tables are available in the go01-aw-dl-default schema?
Show me the first 5 rows of the sales table.
What is the row count and null rate for each column in the orders table?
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

## Registering the Trino Tool in Cloudera AI Studio

1. Open **AI Studio → Tool Catalog → New Tool**.
2. Name the tool (e.g. *Trino Tool*) and point it at this repository
   (GitHub URL or uploaded ZIP).
3. Studio auto-detects `tool.py`.
4. Fill in the **User Parameters** (see table below).  The password field is
   stored as a secret and is never visible to the agent.
5. Click **Save and Publish**.

### Finding your connection details in CDW

| Parameter | Where to find it |
|-----------|-----------------|
| `host` | CDW → Virtual Warehouses → your Trino VW → ··· → Copy JDBC URL (hostname portion) |
| `port` | Always `443` for CDW |
| `http_scheme` | Always `https` |
| `user` | CDP Console → your account → Profile → Workload Username |
| `password` | CDP Console → your account → Profile → Set Workload Password |
| `catalog` | CDW → Virtual Warehouses → your Trino VW → Edit (e.g. `go01-aw-dl-default`) |
| `schema` | Your target database; run `SHOW SCHEMAS;` to list options |
| `verify_ssl` | `true` for public cloud CDW |

> **Tip:** copy values carefully — a stray space in `host` or `http_scheme` will cause
> `Invalid URL` errors at query time.

---

## UserParameters

Set once by the administrator at registration time.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `host` | string | yes | — | Trino coordinator hostname |
| `port` | integer | no | `443` | Coordinator port |
| `http_scheme` | string | no | `https` | `https` or `http` |
| `user` | string | yes | — | Workload / SSO username |
| `password` | string | yes | — | Workload password (stored as a secret) |
| `catalog` | string | yes | — | Default Trino catalog, e.g. `go01-aw-dl-default` |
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
  "columns": [], "rows": [], "truncated": false,
  "formatted": "Query executed successfully (no rows returned)."
}
```

**Error:**
```json
{ "error": "Failed to execute query. Error: <redacted message>" }
```

The workload password is never present in error output.

---

## Behaviour notes

| Feature | Detail |
|---------|--------|
| **Retry** | HTTP 503/504 retried up to 3 times with exponential backoff (2 s, 4 s) |
| **Row cap** | `fetchmany(row_limit)` limits result size; `truncated: true` flagged when hit |
| **Password redaction** | Workload password scrubbed from all error messages |
| **Connection cleanup** | Connection always closed in a `finally` block |
| **Timeout** | `query_timeout_seconds` forwarded as `request_timeout` to the Trino client |

---

## Running tests locally

```bash
pip install -r requirements.txt pytest
pytest test_tool.py -v
```

Tests mock `trino.dbapi.connect` — no live cluster needed.

---

## CI

`.github/workflows/ci.yml` runs `pytest test_tool.py -v` on Python 3.10, 3.11,
and 3.12 on every push and pull request to `main`.
