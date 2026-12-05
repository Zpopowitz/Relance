"""Read-only SQL over schools.sqlite. Personal columns are dropped."""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import quote

from agent.catalog import Catalog

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|attach|detach|create|replace|pragma|vacuum|"
    r"reindex|grant|revoke|truncate|begin|commit|rollback|savepoint|load_extension|"
    r"writefile|readfile)\b",
    re.I,
)
_PERSONAL_TOKENS = {
    "principal",
    "email",
    "e-mail",
    "ssn",
    "social_security",
    "date_of_birth",
    "dob",
    "guardian",
    "student_name",
    "first_name",
    "last_name",
    "parent_name",
}
_ALLOWED_ACTIONS = {20, 21, 31, 33}  # READ, SELECT, FUNCTION, RECURSIVE
_SQLITE_OK = 0
_SQLITE_DENY = 1


def is_personal_column(name: str) -> bool:
    lowered = (name or "").lower()
    tokens = re.split(r"[^a-z0-9]+", lowered)
    if "dob" in tokens:
        return True
    for token in _PERSONAL_TOKENS:
        if token == "dob":
            continue
        if token in lowered:
            return True
    return False


def _connect(path: Path) -> sqlite3.Connection:
    uri = "file:" + quote(path.as_posix()) + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=2)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    started = time.monotonic()

    def progress() -> int:
        if time.monotonic() - started > 3:
            return 1
        return 0

    connection.set_progress_handler(progress, 10000)
    return connection


def _authorizer(action, arg1, arg2, db_name, source):
    if action in _ALLOWED_ACTIONS:
        return _SQLITE_OK
    return _SQLITE_DENY


def _clean_sql(sql: str) -> str | None:
    text = (sql or "").strip()
    if not text:
        return None
    if text.endswith(";"):
        text = text[:-1].rstrip()
    return text


def query_schools(catalog: Catalog, args: dict) -> dict:
    if catalog.sqlite_path is None or catalog.sqlite_file is None:
        return {
            "ok": False,
            "error": (
                "schools.sqlite is not on this machine. "
                "Clone the source data with scripts/fetch_data.sh, or use the project tools, "
                "which read the Relance output files."
            ),
            "data": None,
            "sources": [],
            "notes": [],
        }
    sql = _clean_sql(str(args.get("sql") or ""))
    if not sql:
        return _err("Provide a single SELECT statement.")
    if len(sql) > 2000:
        return _err("Query is too long.")
    if ";" in sql:
        return _err("Only one SELECT statement is allowed.")
    if not re.match(r"(?is)^(select|with)\b", sql):
        return _err("Only a SELECT query is allowed.")
    if _FORBIDDEN.search(sql):
        return _err("That statement is not allowed. The database is opened read-only.")
    try:
        limit = int(args.get("limit") or 25)
    except (TypeError, ValueError):
        limit = 25
    limit = max(1, min(limit, 100))
    try:
        connection = _connect(catalog.sqlite_path)
    except sqlite3.Error as exc:
        return _err(f"Could not open the database: {exc}", [catalog.sqlite_file])
    try:
        connection.set_authorizer(_authorizer)
        try:
            cursor = connection.execute(sql)
        except sqlite3.Error as exc:
            return _err(f"Query was rejected: {exc}", [catalog.sqlite_file])
        description = cursor.description or []
        columns = [item[0] for item in description]
        omitted = [name for name in columns if is_personal_column(name)]
        keep = [index for index, name in enumerate(columns) if name not in omitted]
        if columns and not keep:
            return _err(
                "Every selected column can hold personal data, so no rows were returned.",
                [catalog.sqlite_file],
            )
        fetched = cursor.fetchmany(limit + 1)
        truncated = len(fetched) > limit
        rows = []
        for raw in fetched[:limit]:
            row = {}
            for index in keep:
                value = raw[index]
                if isinstance(value, str) and len(value) > 500:
                    value = value[:500] + "…"
                if isinstance(value, bytes):
                    value = None
                row[columns[index]] = value
            rows.append(row)
        return {
            "ok": True,
            "data": {
                "database": catalog.sqlite_file,
                "columns": [columns[index] for index in keep],
                "omitted_columns": omitted,
                "rows": rows,
                "row_count": len(rows),
                "truncated": truncated,
                "limit": limit,
            },
            "sources": [catalog.sqlite_file],
            "notes": ["Read-only. Personal columns are omitted."],
        }
    finally:
        connection.close()


def describe_schools_schema(catalog: Catalog, args: dict | None = None) -> dict:
    del args
    if catalog.sqlite_path is None or catalog.sqlite_file is None:
        return {
            "ok": False,
            "error": "schools.sqlite is not on this machine.",
            "data": None,
            "sources": [],
            "notes": [],
        }
    try:
        connection = _connect(catalog.sqlite_path)
    except sqlite3.Error as exc:
        return _err(f"Could not open the database: {exc}", [catalog.sqlite_file])
    try:
        names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        tables = []
        for name in names:
            quoted = '"' + name.replace('"', '""') + '"'
            columns = []
            for info in connection.execute(f"PRAGMA table_info({quoted})"):
                column = info[1]
                columns.append(
                    {
                        "name": column,
                        "type": info[2],
                        "withheld_as_personal": is_personal_column(column),
                    }
                )
            tables.append({"name": name, "columns": columns})
        return {
            "ok": True,
            "data": {"database": catalog.sqlite_file, "tables": tables},
            "sources": [catalog.sqlite_file],
            "notes": ["Call describe_schools_schema before writing SQL. Personal columns are dropped from query results."],
        }
    finally:
        connection.close()


def _err(message: str, sources: list[str] | None = None) -> dict:
    return {"ok": False, "error": message, "data": None, "sources": sources or [], "notes": []}
