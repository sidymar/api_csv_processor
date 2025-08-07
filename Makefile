.PHONY: build up down logs clean test migrate heads bench explain

DB_URL ?= postgresql://trips_user:trips_password@localhost:5432/trips_db

migrate:
	ALembic -c database/migrations/alembic.ini upgrade head || alembic -c database/migrations/alembic.ini upgrade head

heads:
	ALembic -c database/migrations/alembic.ini heads || alembic -c database/migrations/alembic.ini heads

bench:
	python3 scripts/bench_ingest.py --api http://localhost:8000 --key $${API_KEY} --rows $${ROWS:-200000} --chunk $${CHUNK:-10000}

explain:
	psql "$(DB_URL)" -f scripts/explain_queries.sql