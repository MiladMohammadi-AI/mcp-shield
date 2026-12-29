FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS dashboard
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE constraints.txt ./
COPY src/ src/
RUN pip install -c constraints.txt . \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin shield \
    && mkdir data && chown shield data
COPY config/ config/
COPY policies/ policies/
COPY test_servers/ test_servers/
COPY results/benchmark.json results/benchmark.json
COPY --from=dashboard /build/dist frontend/dist

USER shield
VOLUME /app/data
EXPOSE 8787
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8787/api/health', timeout=2)"]
# The container's own interface must be reachable. docker-compose.yml publishes it on localhost only.
ENTRYPOINT ["mcp-shield"]
CMD ["demo", "--host", "0.0.0.0"]
