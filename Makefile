.PHONY: migrate lint test

migrate:
	psql "$${KRETS_PG_DSN:-$${DATABASE_URL:-postgresql://krets:krets@127.0.0.1:5432/krets}}" -f schema.sql

lint:
	python3 -m ruff check .

test:
	python3 -m pytest
