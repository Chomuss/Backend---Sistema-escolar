.PHONY: fmt check

fmt:
	isort .
	black .
	ruff check . --fix

check:
	ruff check .
	mypy . || true
