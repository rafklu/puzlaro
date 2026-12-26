# Untested: written in stage A on a computer without Docker. To be verified in stage E.
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

COPY app ./app
RUN useradd --system puzlaro && mkdir /data && chown puzlaro /data
USER puzlaro

ENV DATA_DIR=/data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
VOLUME /data
EXPOSE 8080
CMD [".venv/bin/python", "-m", "app"]
