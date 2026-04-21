"""
Tool to execute SQL queries against a Trino cluster in Cloudera Data Warehouse.

Created by Ravi.
"""

from pydantic import BaseModel, Field
import json
import argparse
import time
from typing import Optional

import trino
from trino.auth import BasicAuthentication


# ---------------------------------------------------------------------------
# Retry configuration
# ---------------------------------------------------------------------------

_RETRYABLE_HTTP_CODES = {503, 504}
_MAX_RETRIES = 3
_BACKOFF_BASE = 2  # seconds — sleeps 2s, 4s between attempts


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class UserParameters(BaseModel):
    """
    Parameters used to configure the tool. Provided once when registering
    the tool in Cloudera AI Studio (connection credentials stay here, not
    in every query call).
    """
    host: str = Field(description="Trino coordinator hostname or IP.")
    port: int = Field(default=443, description="Trino coordinator port (default 443 for HTTPS).")
    http_scheme: str = Field(default="https", description="Protocol: 'https' or 'http'.")
    user: str = Field(description="Trino / workload username.")
    password: str = Field(description="Trino / workload password.")
    catalog: str = Field(description="Default Trino catalog (e.g. 'hive').")
    schema: str = Field(default="default", description="Default Trino schema / database.")
    verify_ssl: bool = Field(
        default=True,
        description="Verify the server TLS certificate. Set False only for self-signed certs.",
    )


class ToolParameters(BaseModel):
    """
    Arguments of a tool call. These descriptions help the AI Agent
    understand what data it needs to extract and pass to this tool.
    """
    query: str = Field(description="The SQL query to execute against Trino.")
    row_limit: Optional[int] = Field(
        default=500,
        description="Maximum number of rows to return (default 500).",
    )
    query_timeout_seconds: Optional[int] = Field(
        default=120,
        description="Query execution timeout in seconds (default 120).",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _redact_password(text: str, password: str) -> str:
    """Replace the literal password with *** in any string (e.g. error messages)."""
    if password:
        return text.replace(password, "***")
    return text


def _execute_with_retry(cursor, query: str, password: str) -> None:
    """
    Execute *query* on *cursor*.
    Retries up to _MAX_RETRIES times on transient HTTP 503/504 errors
    using exponential backoff.
    """
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            cursor.execute(query)
            return
        except Exception as exc:
            exc_str = str(exc)
            is_retryable = any(str(code) in exc_str for code in _RETRYABLE_HTTP_CODES)
            if is_retryable and attempt < _MAX_RETRIES:
                time.sleep(_BACKOFF_BASE ** attempt)
                continue
            raise


# ---------------------------------------------------------------------------
# Main tool function
# ---------------------------------------------------------------------------

def run_tool(config: UserParameters, args: ToolParameters) -> dict:
    """
    Execute a SQL query against a Trino cluster and return the results.

    Returns a dict with keys:
      - columns: list of column names
      - rows:    list of row lists (tab-delimited string also in 'formatted')
      - formatted: human-readable tab-delimited result block
      - truncated: bool — True if row_limit was hit
      - error:   present only on failure, contains a safe (redacted) message
    """
    row_limit = args.row_limit or 500
    timeout = args.query_timeout_seconds or 120
    conn = None

    try:
        conn = trino.dbapi.connect(
            host=config.host,
            port=config.port,
            http_scheme=config.http_scheme,
            auth=BasicAuthentication(config.user, config.password),
            catalog=config.catalog,
            schema=config.schema,
            verify=config.verify_ssl,
            request_timeout=timeout,
        )
        cursor = conn.cursor()

        _execute_with_retry(cursor, args.query, config.password)

        # DDL / DML — cursor.description is None, no rows to fetch
        if cursor.description is None:
            return {
                "columns": [],
                "rows": [],
                "formatted": "Query executed successfully (no rows returned).",
                "truncated": False,
            }

        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchmany(row_limit)
        truncated = len(rows) == row_limit

        if not rows:
            formatted = "Query Results:\n" + "\t".join(columns) + "\n(no rows)"
        else:
            body = "\n".join("\t".join(map(str, cell)) for cell in rows)
            note = f"\n[Results truncated to {row_limit} rows]" if truncated else ""
            formatted = f"Query Results:\n{chr(9).join(columns)}\n{body}{note}"

        return {
            "columns": columns,
            "rows": [list(row) for row in rows],
            "formatted": formatted,
            "truncated": truncated,
        }

    except Exception as error:
        safe_msg = _redact_password(str(error), config.password)
        return {"error": f"Failed to execute query. Error: {safe_msg}"}

    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# AI Studio entrypoint
# ---------------------------------------------------------------------------

OUTPUT_KEY = "tool_output"

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-params", required=True, help="JSON string for tool configuration")
    parser.add_argument("--tool-params", required=True, help="JSON string for tool arguments")
    parsed = parser.parse_args()

    config_dict = json.loads(parsed.user_params)
    params_dict = json.loads(parsed.tool_params)

    config = UserParameters(**config_dict)
    params = ToolParameters(**params_dict)

    output = run_tool(config, params)

    print(OUTPUT_KEY, json.dumps(output))


# ---------------------------------------------------------------------------
# Manual smoke-test (commented out — fill in real credentials before running)
# ---------------------------------------------------------------------------

# def test_tool():
#     config = UserParameters(
#         host="trino.my-cdw-cluster.example.com",
#         port=443,
#         http_scheme="https",
#         user="my_workload_user",
#         password="my_workload_password",
#         catalog="hive",
#         schema="default",
#         verify_ssl=True,
#     )
#     params = ToolParameters(query="SHOW CATALOGS")
#     result = run_tool(config, params)
#     print(json.dumps(result, indent=2))
#
# test_tool()
