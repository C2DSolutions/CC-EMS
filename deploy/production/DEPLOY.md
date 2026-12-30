# EMSwiz production deployment

| Part | Where |
|------|-------|
| Web app | Cloudflare Pages, `app.emswiz.com` (rebuilds on every push to `main`) |
| API, database, background jobs | One Linux server with Docker, `api.emswiz.com` |
| Encrypted backups | Cloudflare R2 bucket `emswiz-backup` |

## Web app (Cloudflare Pages)

Root directory `frontend`, build command `npm run build`, output `dist`.
Variables: `VITE_API_URL=https://api.emswiz.com/api/v1/` and `NODE_VERSION=22`.
They are read at build time, so redeploy after changing them.

## Server

1. Install Docker with the compose plugin. Allow incoming ports 22, 80 and 443 only.
2. In Cloudflare DNS add an `A` record `api` pointing to the server, set to **DNS only**.
3. In R2, create an API token with *Object Read & Write* on `emswiz-backup` only.
4. In the bucket's settings add an **object lifecycle rule** that deletes objects after 30 days. The backup job never deletes anything itself.
5. Clone the repository, copy `deploy/production/.env.example` to `deploy/production/.env` and fill it in. Never commit that file. Keep a copy of `BACKUP_PASSPHRASE` away from the server: without it the backups cannot be opened.
6. From the repository root:

```bash
docker compose -f deploy/production/docker-compose.yml --env-file deploy/production/.env up -d --build
```

The first start runs all database migrations and can take several minutes.

7. Create the first administrator:

```bash
docker compose -f deploy/production/docker-compose.yml --env-file deploy/production/.env exec backend python manage.py createsuperuser
```

## Check it

- `https://api.emswiz.com/api/v1/health/` answers.
- `... ps` shows every service healthy.
- Sign in at `app.emswiz.com` and upload and open a file.

## Backups

A backup runs on first start and nightly at `BACKUP_HOUR` (UTC). Test a restore after setup and then regularly:

```bash
docker compose -f deploy/production/docker-compose.yml --env-file deploy/production/.env exec backup restore.sh
```

It loads the newest backup into a new `restore_check_<time>` database. The live database is not touched.

## Update

```bash
git pull
docker compose -f deploy/production/docker-compose.yml --env-file deploy/production/.env up -d --build
```
