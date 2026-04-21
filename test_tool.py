"""
pytest test suite for tool.py — mocks trino.dbapi.connect so no live cluster
is required.  Run with:  pytest test_tool.py -v
"""
from unittest.mock import MagicMock, patch, call
import pytest

from tool import ExecuteSQLTool, UserParameters


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def user_params():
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


@pytest.fixture()
def tool(user_params):
    return ExecuteSQLTool(user_parameters=user_params)


def _make_mock_conn(description, rows):
    """Return a mock trino connection whose cursor yields *rows* for *description*."""
    cursor = MagicMock()
    cursor.description = description
    cursor.fetchmany.return_value = rows

    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn, cursor


# ---------------------------------------------------------------------------
# Success path — SELECT with rows
# ---------------------------------------------------------------------------

def test_run_success(tool):
    description = [("id",), ("name",)]
    rows = [(1, "Alice"), (2, "Bob")]
    mock_conn, mock_cursor = _make_mock_conn(description, rows)

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = tool._run("SELECT id, name FROM users")

    assert "Query Results:" in result
    assert "id\tname" in result
    assert "Alice" in result
    assert "Bob" in result
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Empty result set
# ---------------------------------------------------------------------------

def test_run_empty_result(tool):
    description = [("col1",), ("col2",)]
    rows = []
    mock_conn, mock_cursor = _make_mock_conn(description, rows)

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = tool._run("SELECT * FROM empty_table")

    assert "no rows" in result.lower()
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# DDL / DML — cursor.description is None
# ---------------------------------------------------------------------------

def test_run_ddl_no_description(tool):
    mock_conn, mock_cursor = _make_mock_conn(description=None, rows=[])

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = tool._run("CREATE TABLE foo (id INT)")

    assert "no rows returned" in result.lower()
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Exception path — password must be redacted
# ---------------------------------------------------------------------------

def test_run_exception_redacts_password(tool):
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.execute.side_effect = Exception(
        "Connection refused: password=s3cr3t! is wrong"
    )
    mock_conn.cursor.return_value = mock_cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = tool._run("SELECT 1")

    assert "s3cr3t!" not in result
    assert "***" in result
    assert "Failed to execute query" in result
    mock_conn.close.assert_called_once()


# ---------------------------------------------------------------------------
# Row limit truncation
# ---------------------------------------------------------------------------

def test_run_row_limit_truncation(tool):
    description = [("n",)]
    rows = [(i,) for i in range(5)]  # fetchmany returns exactly row_limit rows
    mock_conn, mock_cursor = _make_mock_conn(description, rows)

    with patch("tool.trino.dbapi.connect", return_value=mock_conn):
        result = tool._run("SELECT n FROM t", row_limit=5)

    mock_cursor.fetchmany.assert_called_once_with(5)
    assert "truncated to 5 rows" in result


# ---------------------------------------------------------------------------
# Retry on 503
# ---------------------------------------------------------------------------

def test_run_retries_on_503(tool):
    mock_conn = MagicMock()
    cursor = MagicMock()
    cursor.description = [("x",)]
    cursor.fetchmany.return_value = [(42,)]

    # Fail twice with a 503-like message, then succeed
    cursor.execute.side_effect = [
        Exception("HTTP 503 Service Unavailable"),
        Exception("HTTP 503 Service Unavailable"),
        None,
    ]
    mock_conn.cursor.return_value = cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn), \
         patch("tool.time.sleep") as mock_sleep:
        result = tool._run("SELECT x FROM t")

    assert cursor.execute.call_count == 3
    assert mock_sleep.call_count == 2
    assert "42" in result


# ---------------------------------------------------------------------------
# Connection is always closed even when cursor.execute raises immediately
# ---------------------------------------------------------------------------

def test_connection_always_closed_on_error(tool):
    mock_conn = MagicMock()
    cursor = MagicMock()
    cursor.execute.side_effect = Exception("fatal error")
    mock_conn.cursor.return_value = cursor

    with patch("tool.trino.dbapi.connect", return_value=mock_conn), \
         patch("tool.time.sleep"):
        tool._run("SELECT 1")

    mock_conn.close.assert_called_once()
