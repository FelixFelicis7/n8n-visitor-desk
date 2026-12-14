.PHONY: help validate render up import down logs

help:  ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

validate:  ## Static checks on workflows/*.json (same as CI)
	python3 scripts/validate_workflows.py

render: validate  ## Fill .env values into build/workflows/
	python3 scripts/render_workflows.py

up:  ## Start n8n on http://localhost:5678
	docker compose up -d

# Sub-workflows that other workflows call. n8n 2.x runs the *published*
# version of a called workflow, so these must be published after every import.
SUBWORKFLOWS := vdKbAnswer000020 vdClassify000021

import: render  ## Import (or update) all workflows into the running n8n, then publish sub-workflows
	docker compose exec n8n n8n import:workflow --separate --input=/import/workflows
	@for id in $(SUBWORKFLOWS); do docker compose exec n8n n8n publish:workflow --id=$$id; done

down:  ## Stop n8n (data stays in the n8n_data volume)
	docker compose down

logs:  ## Follow n8n logs
	docker compose logs -f n8n
