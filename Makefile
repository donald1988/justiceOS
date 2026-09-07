.PHONY: up down backend-check backend-test backend-lint frontend-lint frontend-build backend-audit frontend-audit db-backup db-restore db-backup-compose db-restore-compose

up:
	docker compose up --build

down:
	docker compose down

backend-check:
	cd backend && python manage.py check

backend-test:
	cd backend && pytest

backend-lint:
	cd backend && ruff check . && mypy config tests

backend-audit:
	cd backend && pip-audit --strict --progress-spinner=off

frontend-lint:
	cd frontend && npm run lint

frontend-build:
	cd frontend && npm run build

frontend-audit:
	cd frontend && npm audit --audit-level=high

# Portable backup via Django's ORM (no docker/mysql/mysqldump binary required).
# Writes a timestamped, gitignored JSON fixture dump to ./backups/.
db-backup:
	mkdir -p backups
	cd backend && python manage.py dumpdata \
		--exclude contenttypes --exclude auth.permission --exclude admin.logentry \
		--exclude sessions.session --indent 2 \
		--output ../backups/justiceos-$$(date +%Y%m%d%H%M%S).json

# Usage: make db-restore FILE=backups/justiceos-20260101120000.json
db-restore:
	@test -n "$(FILE)" || (echo "Usage: make db-restore FILE=backups/<dump>.json" && exit 1)
	cd backend && python manage.py loaddata ../$(FILE)

# Requires the docker-compose "mysql" service to be running (make up).
# Binary mysqldump/mysql dump for the containerized/production-like stack.
db-backup-compose:
	mkdir -p backups
	docker compose exec -T mysql sh -c 'exec mysqldump -u root -p"$$MYSQL_ROOT_PASSWORD" "$$MYSQL_DATABASE"' \
		> backups/justiceos-$$(date +%Y%m%d%H%M%S).sql

# Usage: make db-restore-compose FILE=backups/justiceos-20260101120000.sql
db-restore-compose:
	@test -n "$(FILE)" || (echo "Usage: make db-restore-compose FILE=backups/<dump>.sql" && exit 1)
	docker compose exec -T mysql sh -c 'exec mysql -u root -p"$$MYSQL_ROOT_PASSWORD" "$$MYSQL_DATABASE"' \
		< $(FILE)