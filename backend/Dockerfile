# Build from the repository root: docker build -f backend/Dockerfile .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/srv/data

# git mirrors repositories; ffmpeg prepares voice clips and checks rendered video; libatomic1 is needed by
# Playwright's bundled Node driver (`playwright install` fails on the slim image without it); bubblewrap and socat are
# the OS sandbox the launch-film agent's commands run in (services/brag_runner.py; the api service also needs the
# security options in docker-compose.yml, docs/runbook.md section 13).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ffmpeg libatomic1 bubblewrap socat \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
# The playwright package ships no browser. PDFs, carousels and release screenshots need headless
# Chromium; install it with its system libraries into a shared path the non-root app user can read.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN python -m playwright install --with-deps chromium && chmod -R a+rX /ms-playwright

# Node.js 22 LTS (official build) for the video renderer (Remotion), product screenshots and
# prototype previews. Copied from the official image so npm and npx come with it.
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node --version && npm --version

# Video renderer packages, installed from the lock file before the source is copied (cached until it
# changes), plus the headless browser Remotion renders with, so no download happens during a render.
COPY render/remotion/package.json render/remotion/package-lock.json /srv/render/remotion/
RUN cd /srv/render/remotion && npm ci --no-audit --no-fund && npx remotion browser ensure

# Prototype kit packages, so previews build without a download. The kits stay owned by root: the app
# (and the sandboxed prototype build) only read them.
COPY kits/starter/package.json kits/starter/package-lock.json /srv/kits/starter/
RUN cd /srv/kits/starter && npm ci --no-audit --no-fund

COPY backend/ /srv/backend/
COPY kits/ /srv/kits/
COPY render/ /srv/render/

RUN useradd --create-home --uid 1000 app && mkdir -p /srv/data && chown -R app:app /srv/data /srv/render
USER app
VOLUME ["/srv/data"]
EXPOSE 8000

CMD ["sh", "-c", "python -m app migrate && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
