"""Upgrade 1.3.0 to today's release and go back, with invented data (docs/operations.md).

The way back is the backup taken before the upgrade, restored into its own database.
The upgraded database is neither changed by 1.3.0 nor deleted.
"""

from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest

from .equivalence import harness
from .test_core import NOW
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres
DRIVER = harness.ROOT / "tests/rollback_driver.py"


def release(source, dsn, step: int, **job) -> dict:
    moment = (NOW + timedelta(minutes=step)).isoformat()
    return harness.run(
        source, {"dsn": dsn, "migrations": str(MIGRATIONS), "now": moment, **job}, DRIVER
    )


async def ledger(dsn) -> list[int]:
    connection = await asyncpg.connect(dsn, ssl=False)
    try:
        rows = await connection.fetch("SELECT version FROM cc_schema_migrations ORDER BY version")
        return [row["version"] for row in rows]
    finally:
        await connection.close()


async def test_upgrade_keeps_answers_and_the_backup_leads_back(database, config):
    old, new = harness.original(), harness.ROOT / "src"
    before = release(old, database, 0, config=config, value=True, sequence=1)
    assert before["answers"]["fixture.echo"]["value"] is True

    # The backup before the upgrade. A copy stands in for pg_dump/pg_restore,
    # whose own round trip test_backup.py covers.
    parts = urlsplit(database)
    name = parts.path.removeprefix("/")
    backup = urlunsplit(parts._replace(path=f"/{name}_backup"))
    server = urlunsplit(parts._replace(path="/postgres"))
    control = await asyncpg.connect(server, ssl=False)
    try:
        await control.execute(f'CREATE DATABASE "{name}_backup" TEMPLATE "{name}"')
        try:
            # A restart shows nothing until the source reports again; both releases agree.
            upgraded = release(new, database, 1)
            assert upgraded["revision"] == before["revision"]
            written = release(new, database, 2, value=True, sequence=2)
            assert written == before

            steps = await ledger(database)
            assert release(old, database, 3) == {"refused": "newer_database_schema"}
            assert await ledger(database) == steps, "1.3.0 must leave the newer database alone"

            assert release(old, backup, 1) == upgraded
            assert release(old, backup, 2, value=True, sequence=2) == before
            assert release(new, database, 4, value=False, sequence=3)["answers"] != written
        finally:
            await control.execute(f'DROP DATABASE "{name}_backup" WITH (FORCE)')
    finally:
        await control.close()
