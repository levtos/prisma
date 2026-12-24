"""A local TCP hop to the throw-away database that can stall or drop connections."""

import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urlsplit, urlunsplit


class Proxy:
    def __init__(self, host: str, port: int) -> None:
        self.target = (host, port)
        self.delay = 0.0
        self.down = False
        self.open: set[asyncio.StreamWriter] = set()

    async def serve(self, reader, writer) -> None:
        if self.down:
            writer.transport.abort()
            return
        server_reader, server_writer = await asyncio.open_connection(*self.target)
        self.open |= {writer, server_writer}

        async def pipe(source, sink) -> None:
            try:
                while data := await source.read(65536):
                    if self.delay:
                        await asyncio.sleep(self.delay)
                    sink.write(data)
                    await sink.drain()
            except OSError:
                pass
            finally:
                sink.close()

        await asyncio.gather(pipe(reader, server_writer), pipe(server_reader, writer))

    def cut(self) -> None:
        self.down = True
        for writer in self.open:
            writer.transport.abort()
        self.open.clear()


@asynccontextmanager
async def through_proxy(dsn: str):
    parts = urlsplit(dsn)
    proxy = Proxy(parts.hostname, parts.port or 5432)
    server = await asyncio.start_server(proxy.serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    credentials = parts.netloc.rpartition("@")[0]
    netloc = f"{credentials}@127.0.0.1:{port}" if credentials else f"127.0.0.1:{port}"
    try:
        yield urlunsplit(parts._replace(netloc=netloc)), proxy
    finally:
        server.close()
        proxy.cut()
        await server.wait_closed()
