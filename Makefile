# Loop: tests, images, containers and a container registry.
# `make help` lists every target. Override any variable on the command line, e.g.
#   make up PROJECT=loop-dev
#   make push TAG=2026-10-15

SHELL := /bin/bash
.DEFAULT_GOAL := help

# Compose
PROJECT  ?= loop
COMPOSE  := docker compose -p $(PROJECT) -f docker-compose.yml
SERVICES ?=

# Local tooling
PYTHON   ?= backend/.venv/bin/python
TESTS    ?= tests
PIPELINE ?=

# Images in GCP Artifact Registry (set your own project, region and repository):
#   <region>-docker.pkg.dev/<project>/<repo>/loop-api:YYYY-MM-DD (and -web)
GCP_PROJECT ?= your-gcp-project
GCP_REGION  ?= us-central1
GCP_REPO    ?= loop
REGISTRY    := $(GCP_REGION)-docker.pkg.dev/$(GCP_PROJECT)/$(GCP_REPO)
TAG         ?= $(shell date +%Y-%m-%d)
PLATFORM    ?= linux/amd64
API_IMAGE   := $(REGISTRY)/loop-api
WEB_IMAGE   := $(REGISTRY)/loop-web
# The sign-in mode is baked into the web bundle at build time (native for hosted installs); read only
# that line from .env (never load the whole file: it holds secrets).
WEB_AUTH_MODE = $(or $(shell grep -E '^AUTH_MODE=' .env 2>/dev/null | head -1 | cut -d= -f2-),native)

BACKUP_DIR ?= backups

.PHONY: help
help: ## List targets
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z0-9_-]+:.*?## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

##@ Setup

.PHONY: setup
setup: ## Create the backend venv and install backend and frontend packages
	test -x $(PYTHON) || python3 -m venv backend/.venv
	$(PYTHON) -m pip install -q -r backend/requirements.txt
	cd frontend && npm ci --no-audit --no-fund

.PHONY: env
env: ## Create .env from .env.example (never overwrites an existing .env)
	@if [ -f .env ]; then echo ".env already exists; left unchanged."; else cp .env.example .env && echo "Created .env: fill in the values."; fi

##@ Tests

.PHONY: test
test: test-backend test-frontend ## Run all tests

.PHONY: test-backend
test-backend: ## Backend tests (TESTS=tests/test_auth.py to pick files)
	cd backend && $(abspath $(PYTHON)) -m pytest $(TESTS) -q -p no:warnings

.PHONY: test-security
test-security: ## Security, tenancy and auth tests only
	cd backend && $(abspath $(PYTHON)) -m pytest -q -p no:warnings tests/test_security_hardening.py \
		tests/test_tenant_isolation.py tests/test_auth.py tests/test_auth_hardening.py tests/test_prototype_preview.py

.PHONY: test-frontend
test-frontend: ## Frontend type check and unit tests
	cd frontend && npx tsc --noEmit
	cd frontend && node --test tests/*.test.cjs

##@ Local development (no Docker)

.PHONY: dev-api
dev-api: ## Run the API with reload on 127.0.0.1:8000
	cd backend && $(abspath $(PYTHON)) -m app migrate && $(abspath $(PYTHON)) -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

.PHONY: dev-web
dev-web: ## Run the Next.js dev server on :3000
	cd frontend && npm run dev

##@ Containers (docker compose; reads .env)

.PHONY: check-env
check-env:
	@test -f .env || { echo "No .env: run 'make env' and fill it in."; exit 1; }

.PHONY: build
build: check-env ## Build images (SERVICES="api" to build one)
	$(COMPOSE) build $(SERVICES)

.PHONY: up
up: check-env ## Build if needed and start containers in the background
	$(COMPOSE) up -d --build $(SERVICES)

.PHONY: down
down: ## Stop and remove containers (volumes and data are kept)
	$(COMPOSE) down

.PHONY: restart
restart: ## Restart containers without rebuilding (SERVICES="api")
	$(COMPOSE) restart $(SERVICES)

.PHONY: ps
ps: ## Container status
	$(COMPOSE) ps

.PHONY: logs
logs: ## Follow logs (SERVICES="api")
	$(COMPOSE) logs -f --tail=200 $(SERVICES)

.PHONY: health
health: ## Call the API health check through the web container
	$(COMPOSE) exec -T web wget -qO- http://api:8000/api/healthz && echo

.PHONY: migrate
migrate: ## Apply database migrations in the api container
	$(COMPOSE) exec -T api python -m app migrate

.PHONY: pipelines
pipelines: ## List pipelines and their readiness
	$(COMPOSE) exec -T api python -m app pipelines

.PHONY: run-pipeline
run-pipeline: ## Run one pipeline now and wait (PIPELINE=daily-sync)
	@test -n "$(PIPELINE)" || { echo "Set PIPELINE=<id> (see 'make pipelines')."; exit 1; }
	$(COMPOSE) exec -T api python -m app run $(PIPELINE)

.PHONY: shell
shell: ## Shell in the api container
	$(COMPOSE) exec api bash

.PHONY: db-shell
db-shell: ## psql in the db container
	$(COMPOSE) exec db psql -U productos -d productos

.PHONY: backup-db
backup-db: ## Dump the database to $(BACKUP_DIR)/ (git-ignored)
	@mkdir -p $(BACKUP_DIR)
	@f=$(BACKUP_DIR)/productos-$$(date +%Y%m%d-%H%M%S).dump; \
		$(COMPOSE) exec -T db pg_dump -U productos -d productos -Fc > $$f && test -s $$f && echo "Backup: $$f ($$(du -h $$f | cut -f1))" \
		|| { rm -f $$f; echo "Backup failed."; exit 1; }

.PHONY: restore-db
restore-db: ## Restore a dump: DUMP=backups/<file>.dump (replaces current data)
	@test -f "$(DUMP)" || { echo "Set DUMP=<path to .dump>."; exit 1; }
	@read -p "Replace the database with $(DUMP)? [y/N] " ok && [ "$$ok" = y ]
	$(COMPOSE) exec -T db pg_restore -U productos -d productos --clean --if-exists < $(DUMP)

##@ Images and GCP Artifact Registry

.PHONY: check-gcp
check-gcp:
	@test -n "$(GCP_PROJECT)" || { echo "Set GCP_PROJECT=<gcp project id>."; exit 1; }

.PHONY: gcp-login
gcp-login: check-gcp ## Let docker push to Artifact Registry (needs gcloud auth login)
	gcloud auth configure-docker $(GCP_REGION)-docker.pkg.dev --quiet

.PHONY: image
image: check-gcp ## Build api and web images tagged for the registry (TAG=..., PLATFORM=...)
	docker build --platform $(PLATFORM) -f backend/Dockerfile -t $(API_IMAGE):$(TAG) .
	docker build --platform $(PLATFORM) -f frontend/Dockerfile \
		--build-arg NEXT_PUBLIC_AUTH_MODE=$(WEB_AUTH_MODE) \
		-t $(WEB_IMAGE):$(TAG) .

.PHONY: push
push: image ## Build, then push api and web images tagged with today's date (TAG=YYYY-MM-DD)
	docker push $(API_IMAGE):$(TAG)
	docker push $(WEB_IMAGE):$(TAG)
	@echo "Pushed $(API_IMAGE):$(TAG) and $(WEB_IMAGE):$(TAG)"

.PHONY: release
release: test push ## Run all tests, then build and push

##@ Jenkins (CI image build)

# A CI pipeline calls:
#   make jenkins-build REGISTRIES="<registry>" IMAGE_TAG=<tag>
# It builds BOTH images and pushes them to EVERY registry in REGISTRIES (space-separated).
JENKINS_REGISTRIES ?= loop
GIT_SHA            ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo unknown)
# Jenkins has no .env, so the sign-in mode baked into the web bundle is explicit (hosted installs: native).
JENKINS_AUTH_MODE  ?= native

.PHONY: jenkins-build
jenkins-build: ## CI: build api and web, push to every registry in REGISTRIES (IMAGE_TAG=<date>-<commit>)
	docker buildx build --platform $(PLATFORM) --label git.commit=$(GIT_SHA) \
		$(foreach r,$(or $(REGISTRIES),$(JENKINS_REGISTRIES)),-t $(r)/loop-api:$(IMAGE_TAG)) \
		-f backend/Dockerfile --push .
	docker buildx build --platform $(PLATFORM) --label git.commit=$(GIT_SHA) \
		--build-arg NEXT_PUBLIC_AUTH_MODE=$(JENKINS_AUTH_MODE) \
		$(foreach r,$(or $(REGISTRIES),$(JENKINS_REGISTRIES)),-t $(r)/loop-web:$(IMAGE_TAG)) \
		-f frontend/Dockerfile --push .
	@echo "pushed tag $(IMAGE_TAG) (commit $(GIT_SHA)) to: $(or $(REGISTRIES),$(JENKINS_REGISTRIES))"

##@ Cleanup

.PHONY: clean
clean: ## Remove local caches (pytest, __pycache__, .next)
	find backend -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf backend/.pytest_cache frontend/.next

.PHONY: prune
prune: ## Remove this project's dangling images only (safe on a shared server)
	docker image prune -f --filter label=com.docker.compose.project=$(PROJECT)
