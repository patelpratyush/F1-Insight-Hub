FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
# pg_dump for the daily backup job. Debian's own client is too old for Railway Postgres (16+) and
# pg_dump refuses servers newer than itself, so take client 18 from the PGDG repo: it dumps 16-18.
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && curl -fsSL -o /usr/share/keyrings/pgdg.asc https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-18 \
    && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages ./packages
COPY apps/worker ./apps/worker
RUN uv sync --frozen --no-dev --package f1-worker
ENV PATH="/app/.venv/bin:$PATH"
CMD ["arq", "f1_worker.settings.WorkerSettings"]
