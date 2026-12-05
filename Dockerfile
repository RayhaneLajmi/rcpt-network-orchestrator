FROM python:3.12-slim

# iputils-ping: the "Check devices" feature shells out to ping.
RUN apt-get update && apt-get install -y --no-install-recommends iputils-ping curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --home-dir /data --uid 10001 rcpt

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

# Everything persistent lives under /data: the database, vault key, JWT secret, snapshots and config.json.
ENV HOME=/data RCPT_HOME=/data/.rcpt RCPT_DB_URL=sqlite:////data/rcpt.db RCPT_COOKIE_SECURE=1
WORKDIR /data
USER rcpt
VOLUME /data
EXPOSE 8470

HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -fsS http://127.0.0.1:8470/api/health || exit 1
CMD ["rcpt-server", "--host", "0.0.0.0", "--port", "8470"]
