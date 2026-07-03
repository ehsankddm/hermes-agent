---
name: dokploy
description: "Use when deploying, administering, automating, or troubleshooting Dokploy: self-hosted PaaS setup, applications, Docker Compose/Stack services, domains, databases, backups, CI/CD auto-deploy, API/CLI, clusters, and production hardening."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [dokploy, paas, docker, traefik, deployment, devops, self-hosting]
    related_skills: [github-pr-workflow, github-auth, webhook-subscriptions]
---

# Dokploy

## Overview

Dokploy is an open-source, self-hostable Platform as a Service (PaaS) for deploying and managing applications, databases, and Docker Compose services. It is positioned as a self-hosted alternative to Heroku, Vercel, and Netlify, built around Docker and Traefik.

Core components installed by Dokploy:

| Component | Role |
| --- | --- |
| Next.js app | Dokploy dashboard/API and frontend/backend UI |
| PostgreSQL | Stores Dokploy configuration and operational data |
| Redis | Deployment queues and concurrency/job coordination |
| Traefik | Reverse proxy, load balancer, dynamic routing, TLS |
| Docker Swarm | Used for orchestration features, replicas, updates, rollback behavior |

Primary docs sources:

- Docs: `https://docs.dokploy.com/`
- LLM index: `https://docs.dokploy.com/llms.txt`
- Full LLM docs: `https://docs.dokploy.com/llms-full.txt`
- Repository: `https://github.com/Dokploy/dokploy`
- API docs/Swagger on an instance: `https://<dokploy-host>/swagger`
- API base URL default: `https://<dokploy-host>/api`

## When to Use

Use this skill when the user asks to:

- Install or administer Dokploy on a VPS.
- Deploy apps from GitHub, GitLab, Gitea, Bitbucket, raw Git, Docker image, zip upload, or Docker Compose.
- Configure domains, HTTPS, Traefik, certificates, redirects, or generated `traefik.me` domains.
- Add databases, backups, volume backups, or restore data.
- Set up auto-deploy webhooks or API-triggered deployments.
- Debug failed deployments, 502/Bad Gateway, domain routing, build failures, database connectivity, missing env vars, or registry pulls.
- Decide between Application vs Docker Compose vs Docker Stack deployment types.
- Prepare production deployments with CI-built images, registries, health checks, zero downtime, and rollbacks.

Do **not** use this skill as a substitute for reading current Dokploy docs when exact UI labels or API payloads matter. Dokploy evolves quickly; fetch `llms.txt` / `llms-full.txt` or the relevant docs page for precise details.

## Quick Mental Model

Dokploy has four user-facing service families:

| Thing | Best for | Notes |
| --- | --- | --- |
| **Application** | One service/container app, built from source or image | Domains hot-reload through Traefik file provider; supports Nixpacks/Railpack/Buildpacks/Dockerfile/Docker image/zip |
| **Docker Compose** | Multi-container app using Compose | UI env vars are saved to `.env`; they are **not injected** unless compose references them or uses `env_file`; domain changes require redeploy |
| **Docker Stack** | Swarm-oriented Compose deployment | Some Compose features such as `build` are not available; use registry images; private registries often need `--with-registry-auth` |
| **Database** | Managed Postgres/MySQL/MariaDB/MongoDB/Redis | Internal connection preferred; external exposure only when necessary |

Resource hierarchy:

```text
Organization -> Project -> Environment -> Service
```

Services include Applications, Databases, and Docker Compose deployments.

## Installation Checklist

### Server requirements

Dokploy is meant to run as root on a Linux VPS, not inside a container.

Tested distros from docs include Ubuntu 18.04–24.04, Debian 10–12, Fedora 40, CentOS 8/9.

Minimum recommended resources:

- 2 GB RAM
- 30 GB disk
- Open/free ports: `80`, `443`, `3000`

Port purposes:

| Port | Purpose |
| --- | --- |
| `80` | HTTP traffic via Traefik |
| `443` | HTTPS traffic via Traefik |
| `3000` | Dokploy web interface/API |
| `4500` | Monitoring metrics server, when monitoring is enabled |

### Standard install

```bash
curl -sSL https://dokploy.com/install.sh | sh
```

The install script can install Docker if missing and initializes the Dokploy stack.

### Manual/custom install knobs

Use docs/manual install when ports or deployment parameters need customization. Common environment variables:

| Variable | Use |
| --- | --- |
| `PORT` | Dokploy dashboard/API port instead of 3000 |
| `TRAEFIK_PORT` | HTTP/Traefik port instead of 80 |
| `TRAEFIK_SSL_PORT` | HTTPS/Traefik SSL port instead of 443 |
| `ADVERTISE_ADDR` | Docker Swarm advertise address |
| `RELEASE_TAG` | Dokploy Docker tag: `latest`, `canary`, feature tag, etc. |
| `DATABASE_URL` | External/custom database URL |
| `REDIS_HOST` | External/custom Redis host/URL |
| `TZ` | Timezone |

### Preflight commands

Before installing or debugging installation:

```bash
id -u
uname -a
ss -tulnp | grep -E ':(80|443|3000) '
command -v docker || echo 'docker missing'
docker info 2>/dev/null | head -80
```

If ports are busy, stop/reconfigure the conflicting service before running the installer.

## Deployment Sources / Providers

Dokploy supports these deployment sources:

| Provider/source | Application | Docker Compose | Notes |
| --- | --- | --- | --- |
| GitHub | yes | yes | GitHub App integration can auto-deploy on push by default |
| GitLab | yes | yes | OAuth app setup; auto-deploy via webhook |
| Bitbucket | yes | yes | Similar webhook model |
| Gitea | yes | yes | Similar webhook model |
| Generic Git | yes | yes | HTTPS for public repos; SSH key for private repos |
| Docker image | yes | no | Use registry settings or credentials in app settings |
| Drag/drop `.zip` | yes | no | Manual upload and deploy |
| Raw compose editor | no | yes | Paste Docker Compose directly |

For private Git repositories:

1. In Dokploy, go to SSH Keys and create/generate a key.
2. Copy the public key to the Git provider deploy keys / SSH keys.
3. Use the SSH clone URL, e.g. `git@github.com:user/repo.git`, not the HTTPS URL.
4. Once an SSH key is created, Dokploy will not show the private key again.

## Applications

Applications are single service/container deployments. Use them for typical web apps, APIs, workers, or any project that can be built into one image/container.

Main tabs/capabilities:

| Tab | Purpose |
| --- | --- |
| General | Source, build type, deploy/update/delete/stop actions |
| Environment | Service env vars; multiline values can be wrapped like `'"private_key_here"'` |
| Monitoring | CPU/memory/disk/network graphs while page is open |
| Logs | Container logs and runtime errors |
| Deployments | Last 10 deployments, live build logs, deployment cancellation for queued jobs |
| Domains | Custom or generated domains |
| Advanced | Run command, replicas/cluster/registry, Swarm settings, resources, volumes, ports, Traefik |

### Build types

Dokploy supports multiple build types. The docs emphasize:

- **Nixpacks**: default; easy source-to-image builder.
- **Railpack**: newer optimized successor to Nixpacks.
- **Heroku Buildpacks**: alternative source build system.
- **Dockerfile**: explicit image build from repository Dockerfile.
- **Docker image**: deploy a prebuilt image from a registry.

Nixpacks environment overrides live in the app environment and are prefixed with `NIXPACKS_`:

```text
NIXPACKS_INSTALL_CMD
NIXPACKS_BUILD_CMD
NIXPACKS_START_CMD
NIXPACKS_PKGS
NIXPACKS_APT_PKGS
NIXPACKS_LIBS
NIXPACKS_INSTALL_CACHE_DIRS
NIXPACKS_BUILD_CACHE_DIRS
NIXPACKS_NO_CACHE
NIXPACKS_CONFIG_FILE
NIXPACKS_DEBIAN
```

For static sites, configure the publish directory (for example `dist`) so Dokploy can serve the built files with its optimized NGINX Dockerfile.

### Production recommendation

For serious production apps, prefer building/publishing images in CI/CD and having Dokploy deploy/pull the image, instead of building on the production VPS. Source builds can consume high CPU/RAM/disk and may freeze or degrade the server.

Typical production flow:

1. Add a Dockerfile to the app.
2. Build and push image in GitHub Actions/GitLab CI/Gitea Actions.
3. Store registry credentials in Dokploy.
4. Configure the Dokploy Application to use the image/tag.
5. Trigger deploy by webhook/API or tag push.

Minimal GitHub Actions example:

```yaml
name: Build Docker image
on:
  push:
    branches: ["main"]

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: docker/login-action@v3
        with:
          username: ${{ secrets.DOCKERHUB_USERNAME }}
          password: ${{ secrets.DOCKERHUB_TOKEN }}
      - uses: docker/build-push-action@v6
        with:
          context: .
          file: ./Dockerfile
          push: true
          tags: namespace/example:latest
          platforms: linux/amd64
```

## Docker Compose / Docker Stack

Use Docker Compose when the service naturally has multiple containers, e.g. app + database + worker + queue, or when upstream software ships a compose file.

Dokploy modes:

- **Docker Compose**: standard compose deployment.
- **Stack**: Docker Swarm stack mode; use registry images, not local builds, because some compose features such as `build` are unsupported.

### Environment variables in Compose

Important: Dokploy's Docker Compose environment editor saves variables to a `.env` next to `docker-compose.yml`, but does **not** automatically inject them into containers.

Either use `env_file`:

```yaml
services:
  app:
    image: ghcr.io/acme/app:latest
    env_file:
      - .env
```

Or reference specific variables:

```yaml
services:
  app:
    image: ghcr.io/acme/app:latest
    environment:
      DATABASE_URL: ${DATABASE_URL}
      API_KEY: ${API_KEY}
```

### Persistent storage

For bind mounts, prefer Dokploy's `../files` folder instead of absolute host paths. Absolute host paths may be cleaned up during deployments.

```yaml
services:
  db:
    image: postgres:16
    volumes:
      - ../files/postgres:/var/lib/postgresql/data  # good
      # - /srv/postgres:/var/lib/postgresql/data    # avoid
```

Docker named volumes are also appropriate for many applications.

### Private registry with Docker Stack

When deploying Docker Stack with replicas/private registry, append:

```bash
--with-registry-auth
```

Without it, worker nodes may fail to pull private images with auth/no-such-image errors.

## Domains, HTTPS, and Traefik

Domains are supported for Applications and Docker Compose.

Dokploy domain options:

1. Generated free domains via `traefik.me`.
2. Custom domains pointed to the server IP.

`traefik.me` domains are HTTP-only by default. For HTTPS on `traefik.me`, create/import the `traefik.me` certificate and select certificate provider `None` in the domain settings. For production, prefer a real domain with Let's Encrypt.

### Application domains

Applications use Traefik's file provider. Domain changes hot-reload and do **not** require application redeploy.

Troubleshooting Application domains:

- Inspect the generated Traefik config in the Advanced tab / Traefik file system.
- Check Traefik logs.
- Confirm container port matches the app's actual listen port.

### Docker Compose domains

Docker Compose domains are managed through Traefik Docker labels. Domain changes require redeploy because Traefik reads labels from containers at deployment time.

Recommended method since Dokploy v0.7.0:

1. Open the Docker Compose service.
2. Go to Domains tab.
3. Add domain/port/path in the UI.
4. Use Preview Compose to inspect generated labels/network changes.
5. Redeploy.

Dokploy may add a generated network and labels automatically. If not using isolated deployments, Dokploy adds `dokploy-network` to the selected service; add it to other services if they need connectivity.

Manual advanced Compose routing requires:

- Service attached to `dokploy-network` or the generated network.
- Traefik labels with router rule, entrypoints, service port, TLS/cert resolver if needed.

### Domain field concepts

| Field | Meaning |
| --- | --- |
| Host | Domain name, e.g. `api.example.com` |
| Path | Public route path on the domain |
| Internal Path | Path forwarded to the container |
| Strip Path | Remove public path prefix before forwarding |
| Container Port | Internal container port Traefik should reach |
| HTTPS | Enable TLS |
| Certificate | Select Let's Encrypt or a custom/none provider |

## Auto Deploy and CI/CD

Auto deploy works for:

- Applications
- Docker Compose

GitHub App integration can auto-deploy without extra webhook setup. Other providers generally use webhook URLs.

Webhook flow:

1. Enable Auto Deploy in the service general settings.
2. Copy the Webhook URL from the Deployments/logs tab.
3. Add it to the Git provider webhook settings.
4. Ensure push events are enabled.
5. Ensure the pushed branch matches the branch configured in Dokploy.

Branch mismatch is a common failure: if Dokploy is configured for `feature` and you push `main`, the deployment will not run and may show `Branch Not Match`.

DockerHub auto deploy for Applications triggers only when the pushed tag matches the tag configured in Dokploy.

### API-triggered deploy

Generate API token at `/settings/profile` in API/CLI section. Send it as `x-api-key`.

List projects/services to find IDs:

```bash
curl -X GET 'https://your-domain/api/project.all' \
  -H 'accept: application/json' \
  -H 'x-api-key: <token>'
```

Deploy an application:

```bash
curl -X POST 'https://your-domain/api/application.deploy' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -H 'x-api-key: <token>' \
  -d '{"applicationId":"<applicationId>"}'
```

Use Swagger at `https://<dokploy-host>/swagger` for exact endpoint schemas.

## Preview Deployments

Preview deployments are for GitHub-integrated Applications and are disabled by default. Avoid enabling them on public repositories unless the security implications are acceptable, because external contributors may trigger builds/deployments on your server.

Behavior:

- Triggered when a PR is opened against the configured target branch.
- Updated on new PR commits.
- Cleaned up when the PR is closed/merged.
- Can be filtered by PR labels.
- Default generated domains follow a `preview-${appName}-${uniqueId}.traefik.me` style.
- Custom wildcard domains require DNS `*` pointing to the Dokploy server IP.
- `${{DOKPLOY_DEPLOY_URL}}` can be used in preview environment variables to reference the generated URL.

## Zero Downtime and Rollbacks

Default Docker Swarm behavior may stop the old container while the new one is initializing, causing temporary Bad Gateway errors. Configure health checks and update config for zero downtime and rollback behavior.

Requirements:

- App exposes a health route, e.g. `/health`.
- Container has `curl` installed if using curl-based health check.

Health Check example for app listening on port 3000:

```json
{
  "Test": ["CMD", "curl", "-f", "http://localhost:3000/health"],
  "Interval": 30000000000,
  "Timeout": 10000000000,
  "StartPeriod": 30000000000,
  "Retries": 3
}
```

Update Config example:

```json
{
  "Parallelism": 1,
  "Delay": 10000000000,
  "FailureAction": "rollback",
  "Order": "start-first"
}
```

Rollbacks:

| Type | Behavior | Requirement |
| --- | --- | --- |
| Docker Swarm automatic rollback | Rolls back when new deployment fails health checks | Health check + update config |
| Registry-based manual rollback | Saves each deployment image and lets you roll back to specific deployment versions | Configured Docker registry/credentials |

## Databases

Dokploy supports:

- PostgreSQL
- MySQL
- MariaDB
- MongoDB
- Redis

Database tabs/capabilities include General, Environment, Monitoring, Logs, Backups, and Advanced.

Prefer internal credentials for applications inside Dokploy's network:

| Credential | Meaning |
| --- | --- |
| User | Database username |
| Password | Database password |
| Database Name | DB/schema name |
| Internal Host | Hostname within Dokploy/Docker network |
| Internal Port | Container port |
| Internal Connection URL | Full internal connection string |

External exposure:

- Assign an unused external port only when needed for remote management/tools.
- Use VPN, firewall/IP allowlisting, and strong credentials where possible.
- Avoid exposing databases directly to the public internet unless there is a clear reason.

### Database backups and restore

Dokploy can schedule automated database backups to S3 destinations. Restore from Backup tab by selecting source S3 bucket/file and target database.

Default backup command patterns from docs:

```bash
# Postgres
pg_dump -Fc --no-acl --no-owner -h localhost -U ${databaseUser} --no-password '${database}' | gzip

# MySQL
mysqldump --default-character-set=utf8mb4 -u 'root' --password='${databaseRootPassword}' --single-transaction --no-tablespaces --quick '${database}' | gzip

# MariaDB
mariadb-dump --user='${databaseUser}' --password='${databasePassword}' --databases ${database} | gzip

# MongoDB
mongodump -d '${database}' -u '${databaseUser}' -p '${databasePassword}' --archive --authenticationDatabase=admin --gzip
```

Docs warn that Dokploy-generated backup formats are expected; arbitrary external formats are not guaranteed to restore.

## Dokploy Backups and Volume Backups

Dokploy's system backup backs up:

- `dokploy-postgres` database
- `/etc/dokploy` file system
- Compressed `.zip` uploaded to configured S3 destination

Create: Web Server -> Backups -> Create Backup -> choose S3 destination -> optional cron schedule.

Restore: Web Server -> Backups -> Restore Backup -> choose S3 destination/file -> review summary -> restore.

Restore effects:

- Clears/replaces `/etc/dokploy`.
- Drops/restores `dokploy-postgres` database.
- May require login again.
- If restored onto a different server/IP, update server IP, DNS, Git providers using IP, and recreate `traefik.me` domains.

Volume backups are separate from system backups; use them for service data volumes.

## Schedule Jobs

Dokploy scheduled jobs run via cron expressions and log each execution.

Job types:

| Type | Runs where | Use case |
| --- | --- | --- |
| Application Job | Inside application container via `docker exec` | Run app maintenance commands |
| Compose Job | Inside Compose service container via `docker exec` | Service-specific periodic tasks |
| Server Job | Directly on remote host | Host scripts, backups, cleanup |
| Dokploy Server Job | Inside Dokploy container with Docker socket access | Docker cleanup/management |

Examples:

```bash
# Docker cleanup every 15m: */15 * * * *
docker system prune --force
```

For Compose jobs, do not change `COMPOSE_PROJECT_NAME`; Dokploy uses it to identify the project.

## Clusters and Remote Servers

By default, deployments run on the Dokploy server. Use clusters when services need to run on additional servers.

Cluster requirements:

1. Dokploy server running as manager.
2. At least one extra server with the same architecture.
3. Docker registry configured, because images must be available to other nodes.

Scaling guidance:

- Prefer vertical scaling first (more CPU/RAM on the Dokploy VPS) because it is simpler and less operationally complex.
- Use horizontal scaling (Swarm nodes) when vertical scaling is insufficient.

Docker Swarm roles:

| Role | Purpose |
| --- | --- |
| Manager | Maintains cluster state and schedules services |
| Worker | Runs containers according to manager scheduling |

Storage cleanup caveat: Dokploy does not automatically clean storage on worker/associated nodes that are not the Dokploy server. Add nodes as remote servers and configure cleanup, or schedule cleanup jobs.

## Monitoring

Monitoring setup requires remote server deployment/setup to be complete with all green checks.

Key settings:

| Setting | Default / purpose |
| --- | --- |
| Server refresh rate | 20s; lower is more accurate but heavier |
| Container refresh rate | 20s; lower is more accurate but heavier |
| Server retention days | 2 days |
| Metrics port | 4500 |
| CPU threshold | 0 disables alerts |
| Memory threshold | 0 disables alerts |
| Metrics token | Token for metrics requests |
| Metrics callback URL | Default points at Dokploy notification endpoint |

Open port `4500` if monitoring is enabled. If metrics show failed/no data immediately after setup, wait a few minutes for collection.

## API and CLI

### API authentication

Generate token in `/settings/profile` -> API/CLI section. Use header:

```http
x-api-key: <token>
```

Swagger UI is at:

```text
https://<dokploy-host>/swagger
```

Admins can access by default; user access to API/Swagger/token generation can be granted by admins.

### CLI basics

Docs list CLI areas for applications, authentication, databases, environment, and projects. The CLI requires authentication with an access token generated in profile settings. Consult `https://docs.dokploy.com/docs/cli` and subpages for exact current syntax before using it.

Known CLI command categories from docs:

- `dokploy app create/delete/deploy/stop`
- project management commands
- database management commands
- environment variable management commands
- token-based authentication commands

Because CLI docs have changed spellings/paths (including a documented `enviroment` slug), verify current commands with:

```bash
dokploy --help
dokploy app --help
```

## Common Recipes

### Deploy a basic Next.js app from Dokploy examples

1. Create Application.
2. Select Git provider/source.
3. Repository: `https://github.com/Dokploy/examples.git`
4. Branch: `main`
5. Build path: `/nextjs`
6. Click Deploy.
7. Generate a domain.
8. Visit the generated URL.

### Deploy a private Git app

1. Create SSH key in Dokploy.
2. Add public key to Git provider.
3. Create Application or Compose service.
4. Select Git source and use SSH URL: `git@github.com:user/repo.git`.
5. Set branch/build path.
6. Configure env vars.
7. Add domain with correct container port.
8. Deploy and inspect logs.

### Deploy a Compose app with UI-managed domain

```yaml
version: "3.8"
services:
  app:
    image: ghcr.io/acme/app:latest
    env_file:
      - .env
    ports:
      - 3000
    volumes:
      - ../files/app-data:/data
```

Then:

1. Create Docker Compose service.
2. Paste/upload compose.
3. Add env vars in Environment tab.
4. Add domain in Domains tab with container port `3000`.
5. Preview Compose.
6. Deploy/redeploy.

### Trigger deploy from CI

```bash
APP_ID='<applicationId>'
DOKPLOY_URL='https://dokploy.example.com'
TOKEN='<api-token>'

curl -fsS -X POST "$DOKPLOY_URL/api/application.deploy" \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -H "x-api-key: $TOKEN" \
  -d "{\"applicationId\":\"$APP_ID\"}"
```

### Configure zero downtime

1. Add a fast `/health` route to the app.
2. Ensure `curl` exists inside the container.
3. In Advanced -> Cluster Settings -> Swarm Settings, set Health Check JSON.
4. Set Update Config JSON with `Order: start-first` and `FailureAction: rollback`.
5. Deploy and refresh `/health` while redeploying to verify no Bad Gateway.

## Troubleshooting Playbook

### Install fails

Check:

```bash
id -u
ss -tulnp | grep -E ':(80|443|3000) '
docker info
journalctl -u docker --no-pager -n 100
```

Common causes:

- Not running as root.
- Running in a container or unsupported environment.
- Ports 80/443/3000 already in use.
- Docker not installed or unhealthy.
- Swarm advertise IP wrong; set `ADVERTISE_ADDR` in manual install.

### Domain returns 502/Bad Gateway

Check:

1. Service/container is running.
2. Application listens on `0.0.0.0`, not only `localhost` inside the container.
3. Domain container port matches actual internal port.
4. For Compose, redeployed after domain changes.
5. For Compose, service is attached to the generated/dokploy network.
6. Traefik logs show router/service errors.
7. App startup is slower than health/routing expectations; add health checks.

Useful commands on the server:

```bash
docker ps
docker service ls
docker logs <container>
docker service logs <service> --tail 200
```

### Environment variables missing inside Compose container

Likely cause: variables were saved to `.env` but not injected. Add either:

```yaml
env_file:
  - .env
```

or explicit references:

```yaml
environment:
  DATABASE_URL: ${DATABASE_URL}
```

Redeploy afterward.

### Private repo cannot clone

Check:

- SSH key public half installed at Git provider.
- Using SSH clone URL, not HTTPS.
- Deploy key has repo access.
- Git provider integration token/app has selected the repository.

### Auto deploy not firing

Check:

- Auto Deploy toggle enabled.
- Webhook URL copied from correct service.
- Provider push event enabled.
- Branch pushed equals branch configured in Dokploy.
- DockerHub tag matches configured tag.
- Provider webhook delivery logs show 2xx.

### Private registry image pull fails on workers

For Docker Stack/private registry, add `--with-registry-auth` to the Dokploy command/advanced flags and ensure credentials are saved/tested in registry settings.

### Database connection fails

Check:

- Prefer internal connection URL for in-Dokploy apps.
- Service and database share reachable network/environment.
- External port only if connecting from outside.
- Firewall/security group permits external port if intentionally exposed.
- Credentials copied from current database Connection tab.

### Build freezes or exhausts server

Production fix: build in CI and deploy a prebuilt image. Short-term mitigations: increase RAM/CPU/disk, reduce build concurrency, simplify Dockerfile, enable caching, or use a registry-based deployment.

## Security Notes

- Treat Dokploy API tokens like production secrets. Use `x-api-key` only over HTTPS.
- Do not expose database external ports unless necessary.
- Preview deployments on public repos let external contributors trigger server builds; avoid unless controlled.
- Keep ports 80/443 open only as needed; restrict admin/API/dashboard access where possible.
- Generated `traefik.me` domains are convenient but HTTP-only by default.
- For custom certificates, creating certificate files in Dokploy does not automatically make Traefik use them; the domain/Traefik configuration must select/reference them.
- Once SSH keys are created in Dokploy, private keys are not readable again; store separately if needed.

## Verification Checklist

- [ ] Server has enough RAM/disk and ports `80`, `443`, `3000` are free or intentionally remapped.
- [ ] Dokploy UI/API is reachable at expected host/port.
- [ ] Docker and Swarm are healthy.
- [ ] Source provider credentials/SSH keys/registry credentials are configured and tested.
- [ ] Environment variables are correctly injected (`env_file` or `${VAR}` for Compose).
- [ ] Domain DNS points to the server; container port matches the actual listening port.
- [ ] HTTPS/certificate settings are correct for production.
- [ ] Deployment logs show successful build/pull/start.
- [ ] App health endpoint returns 2xx from outside and, for health checks, inside the container.
- [ ] Backups/S3 destination are configured and a restore path is understood before relying on the service.
- [ ] Auto-deploy/webhook branch/tag matching is verified.
- [ ] Production apps use CI-built images when VPS build resource pressure is a concern.
