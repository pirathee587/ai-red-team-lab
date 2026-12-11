.DEFAULT_GOAL := help
PYTHON ?= python3.12

.PHONY: help backend-install backend-dev backend-test backend-coverage frontend-install frontend-dev frontend-build compose-up compose-down

help:
	@printf '%s\n' 'Targets: backend-install backend-dev backend-test backend-coverage frontend-install frontend-dev frontend-build compose-up compose-down'

backend-install:
	$(PYTHON) -m venv backend/.venv
	backend/.venv/bin/pip install -r backend/requirements.txt

backend-dev:
	cd backend && ../backend/.venv/bin/python -m app

backend-test:
	cd backend && ../backend/.venv/bin/pytest

backend-coverage:
	cd backend && ../backend/.venv/bin/coverage run -m pytest
	cd backend && ../backend/.venv/bin/coverage report

frontend-install:
	cd frontend && npm install

frontend-dev:
	cd frontend && npm start

frontend-build:
	cd frontend && npm run build

compose-up:
	docker compose up --build

compose-down:
	docker compose down
