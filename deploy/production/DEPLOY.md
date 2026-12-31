# EMSwiz production deployment

| Part | Where |
|------|-------|
| Web app | Cloudflare Pages, `emswiz.com` and `app.emswiz.com` (rebuilds on every push to `main`) |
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

## On a PC instead of a server

Uses [docker-compose.pc.yml](docker-compose.pc.yml) and [Caddyfile.pc](Caddyfile.pc): Cloudflare provides HTTPS and reaches the PC through a tunnel, so no router ports are opened. The PC must stay on. Do not add the `A` record from step 2.

1. Install Docker Desktop and turn on **Settings > General > Start Docker Desktop when you sign in**.
2. Fill in `deploy/production/.env` as above, and add:
   - `HTTP_PORT=127.0.0.1:8090` and `HTTPS_PORT=127.0.0.1:8444` (keep them on 127.0.0.1)
   - `TUNNEL_CREDENTIALS=` the path of the tunnel's `.json` file
   - `BACKUP_REMOTE=/backup-local` until the R2 keys are filled in, then `r2:emswiz-backup`
3. Create the tunnel once (`cloudflared` here can be the `cloudflare/cloudflared` Docker image with `~/.cloudflared` mounted):

```bash
cloudflared tunnel login
cloudflared tunnel create emswiz-pc
cloudflared tunnel route dns emswiz-pc api.emswiz.com
```

4. Start it from the repository root:

```bash
docker compose -p emswiz -f deploy/production/docker-compose.yml -f deploy/production/docker-compose.pc.yml --env-file deploy/production/.env --profile tunnel up -d --build
```

The other commands on this page need the same `-p emswiz` and both `-f` files. The first school is created at `emswiz.com/signup`.

## Check it

- `https://api.emswiz.com/api/v1/health/` answers.
- `... ps` shows every service healthy.
- Sign in at `emswiz.com` and upload and open a file.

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
