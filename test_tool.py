"""
pytest test suite for tool.py — mocks trino.dbapi.connect so no live cluster
is required.  Run with:  pytest test_tool.py -v
"""
from unittest.mock import MagicMock, patch
import pytest

from tool import UserParameters, ToolParameters, run_tool


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def config():
    return UserParameters(
        host="trino.example.com",
        port=443,
        http_scheme="https",
        user="testuser",
        password="s3cr3t!",
        catalog="hive",
        schema="default",
        verify_ssl=True,
    )


def _make_mock_conn(description, rows):
    """Return a (conn, cursor) mock pair."""
    cursor = MagicMock()
    cursor.description = description
    cursor.fetchmany.return_value = rows
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn, cursor


# ---------------------------------------------------------------------------
# Success — SELECT with rows
# ---------------------------------------------------------------------------

def test_run_success(config):
    description = [("id",), ("name",)]
    rows = [(1, "Alice"), (2, "Bob")]
    mock_conn, mock_cursor = _make_mock_conn(description, rows)

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = run_tool(config, ToolParameters(query="SELECT id, name FROM users"))

    assert "error" not in result
    assert result["columns"] == ["id", "name"]
    assert [1, "Alice"] in result["rows"]
    assert "id\tname" in result["formatted"]
    assert result["truncated"] is False
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Empty result set
# ---------------------------------------------------------------------------

def test_run_empty_result(config):
    description = [("col1",), ("col2",)]
    mock_conn, _ = _make_mock_conn(description, [])

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = run_tool(config, ToolParameters(query="SELECT * FROM empty_table"))

    assert "error" not in result
    assert result["rows"] == []
    assert "no rows" in result["formatted"].lower()
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# DDL / DML — cursor.description is None
# ---------------------------------------------------------------------------

def test_run_ddl_no_description(config):
    mock_conn, _ = _make_mock_conn(description=None, rows=[])

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = run_tool(config, ToolParameters(query="CREATE TABLE foo (id INT)"))

    assert "error" not in result
    assert "no rows returned" in result["formatted"].lower()
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Exception path — password must be redacted from error key
# ---------------------------------------------------------------------------

def test_run_exception_redacts_password(config):
    mock_conn = MagicMock()
    cursor = MagicMock()
    cursor.execute.side_effect = Exception("auth failure: password=s3cr3t! rejected")
    mock_conn.cursor.return_value = cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = run_tool(config, ToolParameters(query="SELECT 1"))

    assert "error" in result
    assert "s3cr3t!" not in result["error"]
    assert "***" in result["error"]
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Row limit — fetchmany called with correct size; truncated flag set
# ---------------------------------------------------------------------------

def test_run_row_limit_truncation(config):
    description = [("n",)]
    rows = [(i,) for i in range(5)]
    mock_conn, mock_cursor = _make_mock_conn(description, rows)

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = run_tool(config, ToolParameters(query="SELECT n FROM t", row_limit=5))

    mock_cursor.fetchmany.assert_called_once_with(5)
    assert result["truncated"] is True
    assert "truncated to 5 rows" in result["formatted"]


# ---------------------------------------------------------------------------
# query_timeout_seconds forwarded to trino.dbapi.connect
# ---------------------------------------------------------------------------

def test_run_timeout_forwarded(config):
    mock_conn, _ = _make_mock_conn([("x",)], [(1,)])

    with patch("tool.trino.dbapi.connect", return_value=mock_conn) as mock_connect:
        run_tool(config, ToolParameters(query="SELECT 1", query_timeout_seconds=30))

    _, kwargs = mock_connect.call_args
    assert kwargs["request_timeout"] == 30


# ---------------------------------------------------------------------------
# Retry on 503 — execute called 3 times; time.sleep called twice
# ---------------------------------------------------------------------------

def test_run_retries_on_503(config):
    mock_conn = MagicMock()
    cursor = MagicMock()
    cursor.description = [("x",)]
    cursor.fetchmany.return_value = [(42,)]
    cursor.execute.side_effect = [
        Exception("HTTP 503 Service Unavailable"),
        Exception("HTTP 503 Service Unavailable"),
        None,  # success on third attempt
    ]
    mock_conn.cursor.return_value = cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn), \
         patch("tool.time.sleep") as mock_sleep:
        result = run_tool(config, ToolParameters(query="SELECT x FROM t"))

    assert cursor.execute.call_count == 3
    assert mock_sleep.call_count == 2
    assert mock_sleep.call_args_list[0][0][0] == 2   # 2^1
    assert mock_sleep.call_args_list[1][0][0] == 4   # 2^2
    assert "42" in result["formatted"]


# ---------------------------------------------------------------------------
# Non-retryable error stops immediately (no sleep)
# ---------------------------------------------------------------------------

def test_run_non_retryable_error_no_retry(config):
    mock_conn = MagicMock()
    cursor = MagicMock()
    cursor.execute.side_effect = Exception("syntax error at line 1")
    mock_conn.cursor.return_value = cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn), \
         patch("tool.time.sleep") as mock_sleep:
        result = run_tool(config, ToolParameters(query="SELEKT 1"))

    assert cursor.execute.call_count == 1
    mock_sleep.assert_not_called()
    assert "error" in result


# ---------------------------------------------------------------------------
# Connection always closed even when execute raises immediately
# ---------------------------------------------------------------------------

def test_connection_always_closed_on_error(config):
    mock_conn = MagicMock()
    cursor = MagicMock()
    cursor.execute.side_effect = Exception("fatal")
    mock_conn.cursor.return_value = cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn), \
         patch("tool.time.sleep"):
        run_tool(config, ToolParameters(query="SELECT 1"))

    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Output key and JSON-serialisability (mirrors the __main__ entrypoint)
# ---------------------------------------------------------------------------

def test_output_is_json_serialisable(config):
    import json
    from tool import OUTPUT_KEY

    mock_conn, _ = _make_mock_conn([("v",)], [(99,)])

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = run_tool(config, ToolParameters(query="SELECT 99"))

    # Must not raise
    serialised = json.dumps(result)
    assert OUTPUT_KEY == "tool_output"
    assert "99" in serialised
