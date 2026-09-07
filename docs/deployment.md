# Deployment Foundation

## Local Stack

Docker Compose defines MySQL, Redis, Django, Celery worker, Celery Beat, and Next.js services. It is for local development only. The backend applies migrations at local startup; production deployment must run migrations as a controlled, separate release step.

## Production Direction

The initial target is Azure with managed MySQL, Redis, Blob Storage, Key Vault, Azure Monitor/Application Insights, and an application runtime selected between Container Apps and App Service after load, networking, and operational requirements are validated.

Production configuration must use `config.settings.production`, a secret-store-provided `DJANGO_SECRET_KEY`, explicit database and Redis credentials, allowed hosts, HTTPS, managed backups, and health monitoring. Docker Compose secrets, local defaults, and development commands are never production configuration.

## Backup and Restore (Phase 1G)

`make db-backup` runs Django's `dumpdata` against the configured database and writes a timestamped JSON fixture to the gitignored `backups/` directory; `make db-restore FILE=backups/<dump>.json` replays it with `loaddata`. This ORM-level approach needs no `mysql`/`mysqldump` binary and was validated end-to-end against the local MySQL database (a real dump captured 230 objects, and reloading it succeeded). `make db-backup-compose`/`make db-restore-compose FILE=...` are the binary `mysqldump`/`mysql` equivalents against the Compose `mysql` service, for the containerized stack. All of these are local-stack procedures only; production must use the managed database provider's automated backup/point-in-time-restore feature, not manual dumps.

## Current Limitations

Docker and `docker compose` (the daemon/runtime, and therefore the `mysql`/`mysqldump` CLI that ships in its containers) are not installed on the current development machine, so the Compose stack itself and the `db-backup-compose`/`db-restore-compose` targets have been authored but not executed end-to-end here. Container hardening does not have this limitation: `hadolint` and `trivy` were installed locally via `winget` (neither needs a Docker daemon) and both Dockerfiles were scanned for real — two genuine findings (frontend container running as root; both images missing a `HEALTHCHECK`) were found and fixed, and a re-scan is clean. Infrastructure-as-code, deployment automation, and Azure resource provisioning remain later hardening/deployment work.