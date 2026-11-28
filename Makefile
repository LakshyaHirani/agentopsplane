.PHONY: install test lint run docker-build

install:
	python -m pip install -e '.[dev]'

test:
	pytest --cov=agentopsplane --cov-report=term-missing

lint:
	ruff check .

run:
	agentopsplane --reload

docker-build:
	docker build -t agentopsplane:local .
