FROM python:3.12-slim

# Claude Code CLI pro volitelné AI (hromadné odkazy) – verze připnutá, aktualizuje se s aplikací
ARG CLAUDE_CODE_VERSION=2.1.304

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=prod \
    HOST=0.0.0.0 \
    PORT=8080 \
    CONFIG_DIR=/config \
    DATA_DIR=/data \
    PUID=1000 \
    PGID=1000 \
    TZ=Europe/Prague \
    EXTENSION_DIR=/app/extension \
    CHANGELOG_FILE=/app/CHANGELOG.md \
    DISABLE_AUTOUPDATER=1

# Claude Code (nativní instalátor Anthropicu) – binárka do /usr/local/bin, aby ji spustil
# i uživatel PUID; instalační nástroje se po instalaci odstraní
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -fsSL https://claude.ai/install.sh | bash -s "${CLAUDE_CODE_VERSION}" \
    && cp -L /root/.local/bin/claude /usr/local/bin/claude \
    && chmod 0755 /usr/local/bin/claude \
    && rm -rf /root/.local /root/.claude /root/.cache \
    && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* \
    && claude --version

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

# doplněk do Chrome – server ho nabízí ke stažení (Nastavení → Doplněk)
COPY extension/manifest.json /app/extension/manifest.json
COPY extension/src /app/extension/src
COPY extension/icons /app/extension/icons
COPY CHANGELOG.md /app/CHANGELOG.md

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 0755 /usr/local/bin/entrypoint.sh

EXPOSE 8080
VOLUME ["/config"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8080'), timeout=4)"

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["python", "-m", "downloader"]
