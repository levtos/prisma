FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY examples/*-templates-v*.json /examples/
RUN npm run check && npm run build

FROM ghcr.io/astral-sh/uv:0.10.12 AS uv
FROM python:3.14.5-slim-bookworm AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
COPY examples/sleep-templates-v1.json examples/sleep-templates-v1.json
RUN uv sync --frozen --no-dev

# Separate tool environment: it never mixes with the packages of the application.
FROM python:3.14.5-slim-bookworm AS libraries
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends binutils
COPY wuschel/libraries/ /build/
# Tests, headers and symbol tables go before bytecode is written. The bytecode never looks
# at the time of its source, so equal libraries give an equal layer.
RUN uv pip install --no-cache --require-hashes --no-deps \
      --build-constraints /build/build.lock --python /usr/local/bin/python3.14 \
      --target /opt/prisma-libraries -r /build/amd64.lock \
    && rm -rf /opt/prisma-libraries/bin \
    && python -W ignore /build/slim.py /opt/prisma-libraries --strip \
    && python -W ignore -m compileall -q -j 0 --invalidation-mode unchecked-hash /opt/prisma-libraries

FROM python:3.14.5-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends util-linux ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 corecontracts \
    && useradd --uid 10001 --gid 10001 --no-create-home corecontracts \
    && groupadd --gid 10002 prismaworker \
    && useradd --uid 10002 --gid 10002 --no-create-home prismaworker
WORKDIR /app
COPY --from=libraries /opt/prisma-libraries /opt/prisma-libraries
COPY wuschel/libraries/amd64.lock /opt/prisma-libraries.lock
COPY --from=build /app /app
# The base image ships its standard library without bytecode and nothing here may write it
# later: every start, worker and health check would compile the same modules again.
RUN python -m compileall -q -j 0 --invalidation-mode unchecked-hash \
      -x '/(test|tests|idlelib|tkinter|turtledemo|ensurepip|pydoc_data|site-packages)/' \
      /usr/local/lib/python3.14 /app/src
COPY --from=frontend /build/dist /app/frontend
COPY migrations/ /app/migrations/
COPY wuschel/rootfs/entrypoint.sh /entrypoint.sh
RUN chmod 0755 /entrypoint.sh
ARG BUILD_VERSION
ARG BUILD_ARCH
ARG SOURCE_REVISION=unknown
LABEL io.hass.type="app" \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.arch="${BUILD_ARCH}" \
    org.opencontainers.image.source="https://github.com/levtos/prisma" \
    org.opencontainers.image.version="${BUILD_VERSION}" \
    org.opencontainers.image.revision="${SOURCE_REVISION}"
# An empty PYTHONTZPATH selects the pinned tzdata package: Prisma and its tools share one
# set of time zone rules instead of depending on the age of the base image.
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONTZPATH=""
EXPOSE 8787 8099
HEALTHCHECK --interval=30s --timeout=5s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health/live', timeout=3)"]
ENTRYPOINT ["/entrypoint.sh"]
