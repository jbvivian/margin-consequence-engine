"""Run a .sql file against the linked Supabase DB (DATABASE_URL from .env).

Used by seed_db.sh — this machine has no psql, so we execute through psycopg
(already a project dependency). Uses the libpq simple-query protocol
(pgconn.exec_) rather than the extended protocol so a multi-statement script —
including dollar-quoted functions and triggers — runs as a single unit.
"""

import sys
from pathlib import Path

import psycopg

from backend.config import settings


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/_run_sql.py <path-to.sql>")
    sql = Path(sys.argv[1]).read_text()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        result = conn.pgconn.exec_(sql.encode("utf-8"))
        if result.status not in (
            psycopg.pq.ExecStatus.COMMAND_OK,
            psycopg.pq.ExecStatus.TUPLES_OK,
        ):
            sys.exit(f"SQL failed: {result.error_message.decode('utf-8', 'replace')}")
    print(f"applied {sys.argv[1]}")


if __name__ == "__main__":
    main()
