"""Loads the report queries from sql/report_queries.sql and runs them safely.

Used by the "SQL Queries" page of the app and by scripts/run_report_queries.py.
Every query runs inside a transaction that is ROLLED BACK, so UPDATE and DELETE
show their effect (through RETURNING) without changing the stored data.
"""
import os
import re
from dataclasses import dataclass

import psycopg

SQL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sql", "report_queries.sql")


@dataclass
class ReportQuery:
    title: str   # e.g. "Q1. Available rooms ..."
    kind: str    # SELECT + WHERE, JOIN, AGGREGATE, SUBQUERY, UPDATE, DELETE
    sql: str     # the statement, without the trailing semicolon


def load_queries(path=SQL_FILE):
    """Split the .sql file at every '-- @title:' marker and read the '-- @kind:' line under it."""
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"^-- @title:\s*", text, flags=re.M)[1:]
    queries = []
    for block in blocks:
        title, rest = block.split("\n", 1)
        kind = re.search(r"^-- @kind:\s*(.+)$", rest, flags=re.M).group(1).strip()
        sql = "\n".join(l for l in rest.splitlines() if not l.startswith("-- @")).strip().rstrip(";")
        queries.append(ReportQuery(title.strip(), kind, sql))
    return queries


def run_query(conn, q):
    """Run one query and return (column names, rows). Changes are always rolled back.

    Works with an autocommit connection (as the app uses) and with a normal one.
    """
    result = ([], [])
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(q.sql)
                if cur.description:
                    result = ([c.name for c in cur.description], cur.fetchall())
            raise psycopg.Rollback()          # undo UPDATE / DELETE, leave the data untouched
    except psycopg.Rollback:
        pass
    return result
