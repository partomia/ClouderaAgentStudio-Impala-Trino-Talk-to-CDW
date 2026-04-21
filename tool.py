from textwrap import dedent
from typing import Optional, Type
import re
import time

from pydantic import BaseModel, Field
from pydantic import BaseModel as StudioBaseTool  # Required for studio recognition
import trino
from trino.auth import BasicAuthentication


# ---------------------------------------------------------------------------
# Retry helpers
# ---------------------------------------------------------------------------

_RETRYABLE_HTTP_CODES = {503, 504}
_MAX_RETRIES = 3
_BACKOFF_BASE = 2  # seconds


def _redact_password(text: str, password: str) -> str:
    """Replace literal password occurrences in error messages."""
    if password:
        text = text.replace(password, "***")
    return text


def _execute_with_retry(cursor, query: str, password: str) -> None:
    """Execute *query* on *cursor*, retrying on transient HTTP 503/504."""
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            cursor.execute(query)
            return
        except Exception as exc:
            exc_str = str(exc)
            # trino-python-client surfaces HTTP status in the exception message
            is_retryable = any(str(code) in exc_str for code in _RETRYABLE_HTTP_CODES)
            if is_retryable and attempt < _MAX_RETRIES:
                time.sleep(_BACKOFF_BASE ** attempt)
                continue
            raise


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class UserParameters(BaseModel):
    """
    Configuration parameters provided by the user when registering the tool
    in Cloudera AI Studio.  These are used to connect to a specific Trino
    (Cloudera Data Warehouse) endpoint.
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
        description="Verify the server TLS certificate. Set False only for self-signed certs in dev.",
    )


class ExecuteSQLTool(StudioBaseTool):
    """
    A tool to execute any SQL command in Trino (Cloudera Data Warehouse)
    and return the results as a tab-delimited string.
    """

    class ToolParameters(BaseModel):
        """Parameters accepted by the tool at query time."""

        query: str = Field(description="The SQL query to execute.")
        row_limit: Optional[int] = Field(
            default=500,
            description="Maximum number of rows to return (default 500).",
        )
        query_timeout_seconds: Optional[int] = Field(
            default=120,
            description="Query execution timeout in seconds (default 120).",
        )

    name: str = "Execute SQL in Trino"
    description: str = dedent(
        """
        Executes any SQL query against a Trino (Cloudera Data Warehouse) cluster
        and returns the results.  Supports SELECT, DDL, and DML statements.
        DDL/DML statements return a confirmation message instead of rows.
        """
    )
    args_schema: Type[BaseModel] = ToolParameters
    user_parameters: UserParameters

    def _run(
        self,
        query: str,
        row_limit: int = 500,
        query_timeout_seconds: int = 120,
    ) -> str:
        up = self.user_parameters
        conn = None
        try:
            conn = trino.dbapi.connect(
                host=up.host,
                port=up.port,
                http_scheme=up.http_scheme,
                auth=BasicAuthentication(up.user, up.password),
                catalog=up.catalog,
                schema=up.schema,
                verify=up.verify_ssl,
                request_timeout=query_timeout_seconds,
            )
            cursor = conn.cursor()

            _execute_with_retry(cursor, query, up.password)

            # DDL / DML — cursor.description is None
            if cursor.description is None:
                return "Query executed successfully (no rows returned)."

            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchmany(row_limit)

            if not rows:
                return "Query Results:\n" + "\t".join(columns) + "\n(no rows)"

            body = "\n".join("\t".join(map(str, row)) for row in rows)
            truncation_note = (
                f"\n[Results truncated to {row_limit} rows]"
                if len(rows) == row_limit
                else ""
            )
            return f"Query Results:\n{chr(9).join(columns)}\n{body}{truncation_note}"

        except Exception as error:
            safe_msg = _redact_password(str(error), up.password)
            return f"Failed to execute query. Error: {safe_msg}"

        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Manual smoke-test (commented out — fill in real credentials before running)
# ---------------------------------------------------------------------------

# def test_tool():
#     user_params = UserParameters(
#         host="trino.my-cdw-cluster.example.com",
#         port=443,
#         http_scheme="https",
#         user="my_workload_user",
#         password="my_workload_password",
#         catalog="hive",
#         schema="default",
#         verify_ssl=True,
#     )
#
#     tool = ExecuteSQLTool(user_parameters=user_params)
#
#     for q in ["SHOW CATALOGS", "SHOW SCHEMAS", "SELECT 1"]:
#         print(f"\n--- {q} ---")
#         print(tool._run(q))
#
# test_tool()
