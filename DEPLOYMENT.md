# Deploy Cortex on a Linux VM

This single-host profile includes Next.js, FastAPI, one Alembic migration job, PostgreSQL 17 and Nginx. The API and worker use cortex_runtime. Alembic uses cortex_app for migrations. The postgres administrative password stays out of the API container. Only the proxy publishes a host port. Durable application state for this profile lives in the pgdata volume. Review PROJECT_STATUS.md for features and unverified gates before handling real data.

## First launch

Use a VM with Docker Engine and Compose v2 supporting `--wait`. Provision encrypted persistent storage for Docker and a separate encrypted backup destination. Restrict inbound access to your management network until the release gates pass. From a fresh checkout with Python installed, replace memory.example.org with your DNS hostname. The launcher generates three independent database passwords in .env, builds the containers and waits for health checks. Preserve this file across upgrades.

```sh
umask 077
python start.py --host memory.example.org
docker compose ps -a
curl -fsS http://127.0.0.1:8080/api/v1/health
docker compose exec api python create_account.py
```

Use a separate checkout and database volume for local HTTP evaluation. The Compose project name defaults to cortex, so use a distinct COMPOSE_PROJECT_NAME for a second instance and assign a different host port. On a server, terminate TLS on the host and forward requests to loopback. For example, a host Caddyfile for a DNS name pointing to the VM can contain the following block.

```
memory.example.org {
    reverse_proxy 127.0.0.1:8080
}
```

Allow only your intended clients through the edge. Hosted registration is closed. Run the interactive enrollment command above for each account. Apply edge rate limits per authenticated client or source address. The process-local login guard sees the proxy as one client, so repeated attempts can affect other users. The inner Nginx request limit is 16 MiB. API limits can be smaller. Check that login creates a Secure cookie, the health endpoint returns 200, a project persists after restarting the API, and a separate account cannot read it.

Keep .env outside version control and restrict Docker access. Compose renders secrets into container environments. Avoid sharing diagnostic dumps. For password rotation stop API writes, use `docker compose exec db psql -U postgres -d cortex` and the interactive `\password cortex_app`, `\password cortex_runtime` or `\password postgres` command, synchronize the new hex value in the secret store and .env, then recreate services. The initialization script only runs on a fresh volume.

## Maintenance and delivery

CI runs API tests and a separate Compose build with a registration smoke test. A manually dispatched workflow also packages Linux images. Only use artifacts from a reviewed commit with both jobs passing. On a matching CPU architecture, check out that commit, load the artifact with `docker load -i cortex-images.tar.gz` and provision the variables in .env.example and run `docker compose up -d --no-build --wait`. Record image digests and pin reviewed base images for a production release. Public image tags and transitive Python dependencies can change.

Before upgrading stop writes at the edge, capture a backup, stop api and web, then deploy. Confirm migrate exited with code 0. Investigate failed starts using `docker compose logs --tail 100 migrate api proxy` locally. Monitor health, HTTP status and duration, DB disk use, backup age and restart counts. The proxy access log includes the upstream request ID when available. Configure host log rotation and alerts. Avoid deleting volumes on shutdown.

## Backup and recovery drill

Run the following under a scheduler on the Linux host with a daily cadence or more frequently according to the recovery objective. The backup directory must already exist on the encrypted destination. Store an additional off-host encrypted copy, verify its checksum, and expire copies according to the deletion policy. A user exchange file omits infrastructure state and credentials.

```sh
set -eu
umask 077
backup="/mnt/backups/cortex-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db pg_dump -U postgres -Fc -d cortex > "$backup"
docker compose exec -T db pg_restore --list < "$backup" > /dev/null
sha256sum "$backup" > "$backup.sha256"
```

Monthly, use a fresh isolated stack on a separate host with the matching release and new passwords. Transfer the dump and checksum to the same absolute path. Set `backup` to that path. Run the following before starting any application containers. The destination must be empty.

```sh
set -eu
sha256sum -c "$backup.sha256"
docker compose up -d --wait db
docker compose exec -T db pg_restore -U postgres --role=cortex_app --no-owner --no-acl \
  --exit-on-error --single-transaction -d cortex < "$backup"
docker compose exec -T db psql -U postgres -d cortex -c 'SELECT version_num FROM alembic_version'
docker compose up -d --no-build --wait
```

Keep recovery isolated until you invalidate restored sessions and reconcile deleted records, revoked keys and later audit activity. Compare counts, representative sources, historical versions and permissions with the source system. Record duration and data loss window. For rollback, keep the failed volume offline, restore the pre-upgrade dump and previous images to a new stack, validate before switching traffic, and reconcile writes made after the dump. A dump alone cannot recover changes since its snapshot.

## Worker and release checks

The worker uses the API image and database after migration. Include worker in stop and restart operations during maintenance. Inspect worker restarts, jobs.status, attempts and the account audit. Test an upload over 100 KB and confirm completion. A healthy web endpoint alone cannot establish worker availability. Apply memory and CPU limits for untrusted document parsing and keep this profile private until parser isolation is validated.
