.PHONY: install dev backend frontend

install:
	uv sync
	npm --prefix src/frontend install

# Starts both servers; Ctrl+C stops them.
dev:
	$(MAKE) -j2 backend frontend

backend:
	uv run uvicorn --app-dir src backend.api:app --reload --reload-dir src/backend --port 8000

frontend:
	npm --prefix src/frontend run dev
