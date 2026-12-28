SHELL := /bin/bash
.DEFAULT_GOAL := all

BUCKET ?= agent-monitor-634510061385-us-east-1
REGION ?= $(shell aws configure get region || echo us-east-1)

.PHONY: all step1-bucket step2-env step3-secrets step4-up ps logs restart-langfuse check-env

all: step1-bucket step2-env step3-secrets step4-up

step1-bucket:
	@aws s3api head-bucket --bucket "$(BUCKET)" >/dev/null 2>&1 || aws s3 mb "s3://$(BUCKET)" --region "$(REGION)"

step2-env:
	@test -f .env || cp .env.example .env
	@KEY_ID="$$(aws configure get aws_access_key_id)"; \
	SECRET="$$(aws configure get aws_secret_access_key)"; \
	sed -i "s|^AWS_BUCKET=.*|AWS_BUCKET=$(BUCKET)|" .env; \
	sed -i "s|^AWS_DEFAULT_REGION=.*|AWS_DEFAULT_REGION=$(REGION)|" .env; \
	if [ -n "$$KEY_ID" ]; then sed -i "s|^AWS_ACCESS_KEY_ID=.*|AWS_ACCESS_KEY_ID=$$KEY_ID|" .env; fi; \
	if [ -n "$$SECRET" ]; then sed -i "s|^AWS_SECRET_ACCESS_KEY=.*|AWS_SECRET_ACCESS_KEY=$$SECRET|" .env; fi

step3-secrets:
	@test -f .env || cp .env.example .env
	@grep -q '^NEXTAUTH_SECRET=troque-' .env && sed -i "s|^NEXTAUTH_SECRET=.*|NEXTAUTH_SECRET=$$(openssl rand -base64 32 | tr -d '\n')|" .env || true
	@grep -q '^SALT=troque-' .env && sed -i "s|^SALT=.*|SALT=$$(openssl rand -base64 32 | tr -d '\n')|" .env || true
	@grep -q '^ENCRYPTION_KEY=troque-' .env && sed -i "s|^ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$$(openssl rand -hex 32)|" .env || true

step4-up: check-env
	docker compose up --build -d
	docker compose ps

check-env:
	@grep -E '^(AWS_BUCKET|AWS_DEFAULT_REGION|AWS_ACCESS_KEY_ID)=' .env

ps:
	docker compose ps

logs:
	docker compose logs -f generator

restart-langfuse:
	docker compose restart generator dashboard
# --- OTel traces ---
COMPOSE_FILE ?= docker-compose.yml
TAIL ?= 400
TAIL := $(or $(n),$(TAIL))

.PHONY: traces traces-tail
traces:
	@docker compose -f $(COMPOSE_FILE) logs --no-log-prefix --tail=$(TAIL) mcp_server | python3 scripts/parse_traces.py

traces-tail:
	@$(MAKE) traces TAIL=$(or $(n),200)
.PHONY: traces-table traces-tree
traces-table:
	@docker compose -f $(COMPOSE_FILE) logs --no-log-prefix --tail=$(TAIL) mcp_server | python3 scripts/parse_traces.py --format table

traces-tree:
	@docker compose -f $(COMPOSE_FILE) logs --no-log-prefix --tail=$(TAIL) mcp_server | python3 scripts/parse_traces.py --format tree

.PHONY: dash dash-logs
dash:
	docker compose up -d --build dashboard
	@echo "Dashboard disponível em http://localhost:8501"

dash-logs:
	docker compose logs -f --tail=100 dashboard
