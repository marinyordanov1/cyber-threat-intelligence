PYTHON := .venv/bin/python
PIP := .venv/bin/pip
UVICORN := .venv/bin/uvicorn
PYTEST := .venv/bin/pytest

.PHONY: install run test refresh

install:
	$(PIP) install -r requirements.txt

run:
	$(UVICORN) app.main:app --reload

test:
	$(PYTEST)

refresh:
	curl -X POST "http://127.0.0.1:8000/api/v1/refresh?force=true"
