"""A database name with several addresses, one of which does not let Prisma in (#342)."""

import asyncio
import socket
import ssl
import struct
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest

from core_contracts import database_address
from core_contracts.database_address import DatabaseAddressRefused, connect, known_address
from core_contracts.errors import diagnostic_code
from core_contracts.persistence import PostgresStore
from core_contracts.setup import Connection, probe

from .load.household import MIGRATIONS
from .test_postgres import database  # noqa: F401

NAME = "database.example.test"
OPEN, CLOSED = "127.0.0.1", "127.0.0.2"


async def refuse(reader, writer):
    """What PostgreSQL answers when its access rules reject an address."""
    length = struct.unpack("!i", await reader.readexactly(4))[0]
    await reader.readexactly(length - 4)
    body = b"SFATAL\0C28000\0Mno entry for this address\0\0"
    writer.write(b"E" + struct.pack("!i", len(body) + 4) + body)
    await writer.drain()
    writer.close()


@pytest.fixture
async def two_addresses(database, monkeypatch):  # noqa: F811
    """The same name and port: one address forwards to the test database, one refuses."""
    target = urlsplit(database)
    tried = []

    async def forward(reader, writer):
        tried.append(OPEN)
        upstream_reader, upstream = await asyncio.open_connection(target.hostname, target.port)

        async def copy(source, sink):
            try:
                while part := await source.read(65536):
                    sink.write(part)
                    await sink.drain()
            except OSError:
                pass
            finally:
                sink.close()

        await asyncio.gather(copy(reader, upstream), copy(upstream_reader, writer))

    async def closed(reader, writer):
        tried.append(CLOSED)
        await refuse(reader, writer)

    good = await asyncio.start_server(forward, OPEN, 0)
    port = good.sockets[0].getsockname()[1]
    bad = await asyncio.start_server(closed, CLOSED, port)
    order = [CLOSED, OPEN]
    resolve = socket.getaddrinfo

    def resolved(host, *args, **options):
        if host != NAME:
            return resolve(host, *args, **options)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (item, port)) for item in order]

    monkeypatch.setattr(socket, "getaddrinfo", resolved)
    monkeypatch.setattr(database_address, "_known", {})
    credentials = target.netloc.rpartition("@")[0]
    dsn = urlunsplit(target._replace(netloc=f"{credentials}@{NAME}:{port}"))
    yield dsn, port, order, tried
    good.close()
    bad.close()


@pytest.mark.postgres
async def test_the_refused_address_is_passed_and_the_open_one_kept(two_addresses):
    dsn, port, _, tried = two_addresses
    first = await connect(dsn, ssl=False)
    assert await first.fetchval("SELECT 1") == 1
    await first.close()
    assert tried == [CLOSED, OPEN]
    assert known_address(NAME, port) == OPEN
    second = await connect(dsn, ssl=False)
    await second.close()
    # The working address comes first from now on, whatever the name service answers.
    assert tried == [CLOSED, OPEN, OPEN]


@pytest.mark.postgres
async def test_main_connection_pool_and_setup_use_the_same_way(two_addresses):
    dsn, port, _, tried = two_addresses
    store = PostgresStore(dsn, MIGRATIONS, tls=False)
    await store.open()
    try:
        assert await store.pool.fetchval("SELECT 1") == 1
        assert tried.count(CLOSED) == 1
    finally:
        await store.close()
    parsed = urlsplit(dsn)
    connection = Connection(
        host=NAME,
        port=port,
        database=parsed.path.removeprefix("/"),
        user=parsed.username,
        password=parsed.password or "",
        sslmode="disable",
    )
    # Reaching the checks proves the login; the test role is a superuser and is rejected there.
    with pytest.raises(ValueError, match="application_role_too_privileged"):
        await probe(connection)


@pytest.mark.postgres
async def test_a_name_that_only_refuses_says_so(two_addresses):
    dsn, _, order, _ = two_addresses
    order[:] = [CLOSED]
    with pytest.raises(DatabaseAddressRefused) as caught:
        await connect(dsn, ssl=False)
    assert diagnostic_code(caught.value, location=True) == "database_address_refused"
    assert isinstance(caught.value, OSError)  # retried like any other lost connection


async def test_a_wrong_password_is_not_tried_everywhere(monkeypatch):
    tried = []

    async def failing(_dsn, *, host, **_options):
        tried.append(host)
        raise asyncpg.InvalidPasswordError("synthetic")

    async def both(_host, _port):
        return [CLOSED, OPEN]

    monkeypatch.setattr(database_address.asyncpg, "connect", failing)
    monkeypatch.setattr(database_address, "addresses", both)
    with pytest.raises(asyncpg.InvalidPasswordError):
        await connect(f"postgresql://user@{NAME}/synthetic")
    assert tried == [CLOSED]


async def test_the_certificate_is_checked_against_the_name(monkeypatch):
    seen = []

    async def connected(_dsn, *, host, ssl, **_options):
        seen.append((host, ssl))
        return object()

    async def one(_host, _port):
        return [OPEN]

    monkeypatch.setattr(database_address.asyncpg, "connect", connected)
    monkeypatch.setattr(database_address, "addresses", one)
    monkeypatch.setattr(database_address, "_known", {})
    await connect(f"postgresql://user@{NAME}/synthetic", ssl=ssl.create_default_context())
    ((host, context),) = seen
    assert host == OPEN and context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    checked = context.wrap_bio(ssl.MemoryBIO(), ssl.MemoryBIO(), server_hostname=OPEN)
    assert checked.server_hostname == NAME
