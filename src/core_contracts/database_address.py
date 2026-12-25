"""Reach a database whose name has several addresses, when only some of them let Prisma in.

The driver tries the next address when one does not answer, but not when one answers and
refuses. Here every address gets its turn, and the one that worked is tried first from
then on. The certificate is still checked against the name, never against the address.
"""

import asyncio
import socket
import ssl
from typing import Any
from urllib.parse import urlsplit

import asyncpg

REFUSED = "database_address_refused"
# The address that last let this process in, per name and port.
_known: dict[tuple[str, int], str] = {}


class DatabaseAddressRefused(ConnectionError):
    """The database answered at every address and lets this user in at none of them."""

    def __init__(self) -> None:
        super().__init__(REFUSED)


def refused(error: BaseException) -> bool:
    """The access rules reject the address. A wrong password is the same at every address."""
    return isinstance(error, asyncpg.InvalidAuthorizationSpecificationError) and not isinstance(
        error, asyncpg.InvalidPasswordError
    )


def known_address(host: str, port: int) -> str | None:
    return _known.get((host, port))


def remember_address(host: str, port: int, address: str | None) -> None:
    if address:
        _known[host, port] = address


async def addresses(host: str, port: int) -> list[str]:
    """Every address of the name, the one that worked before first."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return [host]  # asyncpg asks once more and says itself why the name leads nowhere
    unique = list(dict.fromkeys(str(entry[4][0]) for entry in found))
    known = known_address(host, port)
    return sorted(unique, key=lambda address: address != known)


def _named(context: ssl.SSLContext, host: str) -> ssl.SSLContext:
    """Check the certificate against ``host`` although the connection goes to an address."""
    wrap = ssl.SSLContext.wrap_bio

    def wrap_bio(*args: Any, **options: Any) -> ssl.SSLObject:
        return wrap(context, *args, **{**options, "server_hostname": host})

    context.wrap_bio = wrap_bio  # type: ignore[method-assign]
    return context


async def connect(dsn: str | None = None, **options: Any) -> asyncpg.Connection[Any]:
    """``asyncpg.connect`` that also passes an address which refuses to let Prisma in."""
    parsed = urlsplit(dsn or "")
    host = options.pop("host", None) or parsed.hostname
    port = int(options.pop("port", None) or parsed.port or 5432)
    if not host:
        direct: asyncpg.Connection[Any] = await asyncpg.connect(dsn, **options)
        return direct
    tls = options.get("ssl")
    if isinstance(tls, ssl.SSLContext):
        options["ssl"] = _named(tls, host)
    closed: Exception | None = None
    failed: Exception | None = None
    for address in await addresses(host, port):
        try:
            connection: asyncpg.Connection[Any] = await asyncpg.connect(
                dsn, host=address, port=port, **options
            )
        except asyncpg.InvalidAuthorizationSpecificationError as error:
            if not refused(error):
                raise
            closed = error
        except OSError as error:  # TimeoutError included: this address does not answer
            failed = error
        else:
            remember_address(host, port, address)
            return connection
    if closed is not None:
        raise DatabaseAddressRefused() from closed
    raise failed or ConnectionError("database_name_unresolved")
