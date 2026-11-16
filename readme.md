# PII Masking Service

[![CI](https://github.com/ranakaraa/pii-masking/actions/workflows/ci.yml/badge.svg)](https://github.com/ranakaraa/pii-masking/actions/workflows/ci.yml)

An asynchronous backend that masks personal data in Turkish text. Clients submit text through a REST API, a background worker processes it, and the masked result is fetched later by job id.

> **Status:** portfolio and learning project, built to practise REST APIs, PostgreSQL and Redis, Docker, CI/CD and Kubernetes. It is not production-ready. Use synthetic data only and read [Known limitations](#known-limitations) before trusting the output.

## What it masks

| Data | Placeholder | Method |
|---|---|---|
| E-mail addresses | `[EMAIL]` | Regex |
| Turkish IBANs | `[IBAN]` | Regex |
| TCKN (11-digit national ID) | `[TCKN]` | Regex |
| Turkish mobile phone numbers | `[PHONE]` | Regex |
| Person names | `[PERSON]` | Turkish NER model (optional, see [Configuration](#configuration)) |

Examples:

```
"Mail: ayse@example.com"                           ->  "Mail: [EMAIL]"
"Ayse Yilmaz ve Mehmet Demir dun Istanbul'a gitti" ->  "[PERSON] ve [PERSON] dun Istanbul'a gitti"
```

Only the `PER` (person) label of the NER model is masked. Places and organisations are left alone, because masking every city name would destroy the text.

## Architecture

```mermaid
flowchart LR
    C[Client] -->|POST /jobs| API
    API -->|insert job: queued| PG[(PostgreSQL)]
    API -->|push job id| R[(Redis)]
    R -->|reliable pop| W[Worker]
    W -->|read input, write result| PG
    C -->|GET /jobs/id| API
    API -->|read job| PG
```

1. `POST /jobs` stores the text in PostgreSQL with status `queued`, pushes the job id onto a Redis list and returns `202 Accepted` with the id.
2. The worker moves the id from the queue to a `processing` list, masks the text, stores the result and marks the job `done`.
3. `GET /jobs/{id}` returns the status and, once finished, the masked text.

Job status: `queued` → `processing` → `done` or `failed`. A job that fails is retried up to 3 attempts before it is marked `failed`.

## Tech stack

- Python 3.12, FastAPI, SQLAlchemy, Alembic
- PostgreSQL 16, Redis 7
- Hugging Face Transformers (CPU PyTorch) with `akdeniz27/bert-base-turkish-cased-ner`
- Docker and Docker Compose, Kubernetes manifests
- pytest, GitHub Actions, GitHub Container Registry (GHCR)

## Quick start (Docker Compose)

Requirements: Docker Desktop (or Docker Engine with the Compose plugin).

```bash
git clone https://github.com/ranakaraa/pii-masking.git
cd pii-masking

cp .env.example .env            # PowerShell: Copy-Item .env.example .env
```

Generate an API key and put it in `.env` as `API_KEY`. Also replace the placeholder database password:

```bash
docker compose run --rm --no-deps api python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Start everything:

```bash
docker compose up -d --build
curl http://localhost:8000/health
```

- The API listens on `http://localhost:8000`. Interactive docs are at `/docs` (use the **Authorize** button to enter your API key).
- PostgreSQL is published on host port `15432` (Windows can reserve port 5432).
- **First start:** the worker downloads the NER model from Hugging Face and caches it in the `hf_cache` volume. On a slow connection this takes a while. To skip it, set `ENABLE_NER` to `"false"` in the `worker` service of `docker-compose.yml`.
- Database migrations run automatically when the `api` container starts.

Stop with `docker compose stop`. `docker compose down -v` also deletes the database volume.

## API

All job endpoints require an `X-API-Key` header. `/health` and `/docs` are not protected.

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Checks PostgreSQL and Redis. `200` when both respond, `503` otherwise. |
| `POST` | `/jobs` | Creates a job. Body: `{"text": "..."}`, 1 to 100,000 characters. Returns `202`. |
| `GET` | `/jobs/{id}` | Returns the job. `404` if it does not exist (or was already cleaned up). |

Create a job:

```bash
curl -X POST http://localhost:8000/jobs \
  -H "X-API-Key: <your-key>" \
  -H "Content-Type: application/json" \
  -d '{"text": "Mail: ayse@example.com"}'
```

```json
{
  "id": "6723f86c-1fce-4fa4-a838-a3033f9f540a",
  "status": "queued",
  "result_text": null,
  "created_at": "2026-11-09T19:19:11.124124Z"
}
```

Fetch the result with `GET /jobs/<id>` a moment later:

```json
{
  "id": "6723f86c-1fce-4fa4-a838-a3033f9f540a",
  "status": "done",
  "result_text": "Mail: [EMAIL]",
  "created_at": "2026-11-09T19:19:11.124124Z"
}
```

The original text is never returned by the API. Missing or invalid input returns `422`; a missing or wrong API key returns `401`.

On PowerShell, use `curl.exe` and escape the inner quotes, or use the `/docs` page.

## Configuration

Settings are environment variables. Compose reads them from `.env`.

| Variable | Description | Default |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database credentials, used by Compose and the Kubernetes Secret | see `.env.example` |
| `API_KEY` | Shared secret expected in the `X-API-Key` header | required |
| `DATABASE_URL` | SQLAlchemy URL, assembled by Compose and Kubernetes from the values above | set by deployment |
| `REDIS_URL` | Redis URL | set by deployment |
| `ENABLE_NER` | Turns on name masking with the NER model in the worker | `false` (`true` in Compose) |
| `JOB_RETENTION_HOURS` | Finished jobs older than this are deleted | `24` |
| `LOG_LEVEL` | Log level | `INFO` |

Never commit `.env`; it is listed in `.gitignore`. `.env.example` contains placeholders only.

## Kubernetes

The `k8s/` folder contains manifests for a namespace, PostgreSQL (with a PVC), Redis, a ConfigMap, a migration Job, the API and the worker. They were tested on a local Docker Desktop cluster (kubeadm, single node).

Current state of the manifests:

- The **API and the migration Job** pull `ghcr.io/ranakaraa/pii-masking-api:sha-<commit>` with an image pull secret named `ghcr-pull` (the package is private).
- The **worker** uses a locally built image `pii-worker:local`, because the PyTorch image is large. NER is disabled in the cluster (`ENABLE_NER: "false"` in the ConfigMap).
- On another cluster you must either build the images locally (`docker build -t pii-api:local .` and `docker build -f Dockerfile.worker -t pii-worker:local .`) and change the `image:` lines, or provide your own registry and pull secret.

Apply in this order (adjust file names to what is in `k8s/`):

```bash
kubectl apply -f k8s/00-namespace.yml
kubectl create secret generic app-env -n pii --from-env-file=.env

kubectl apply -f k8s/10-postgres.yml -f k8s/20-redis.yml
kubectl wait --for=condition=ready pod -l app=postgres -n pii --timeout=120s

kubectl apply -f k8s/30-configmap.yml -f k8s/40-migrate-job.yml
kubectl wait --for=condition=complete job/migrate -n pii --timeout=120s

kubectl apply -f k8s/50-api.yml -f k8s/60-worker.yml
kubectl port-forward -n pii svc/api 8000:8000
```

Then use `http://localhost:8000` as in the Compose section. Note that `git push` does not update the cluster: after CI publishes a new image, update the tag in the manifest and run `kubectl apply` again.

## Development and tests

Tests run inside the API image, so nothing has to be installed on the host:

```bash
docker compose run --rm --no-deps -v "${PWD}:/code" api sh -c "pip install -q -r requirements-dev.txt && python -m pytest -v"
```

(In bash, use `$(pwd)` instead of `${PWD}`.) The tests use an in-memory SQLite database and a fake Redis, so they need no running services. The NER model is replaced by a fake in tests, so they do not need PyTorch either.

Schema changes go through Alembic:

```bash
docker compose exec api alembic revision --autogenerate -m "describe the change"
# review the generated file in migrations/versions/, then restart the api container
```

## CI/CD

`.github/workflows/ci.yml` has two jobs:

1. **test**: runs the test suite on every push to `main` and on pull requests.
2. **publish**: after the tests pass on a push to `main`, builds the `api` and `worker` images and pushes them to GHCR, tagged `sha-<commit>` and `latest`.

Deployment to a cluster is manual (see [Kubernetes](#kubernetes)).

## Design notes

- **Reliable queue.** The worker moves job ids from `jobs:queue` to `jobs:processing` (`BLMOVE`) instead of popping them, and removes them when the job is finished. If the worker crashes mid-job, the id is still in the processing list and is requeued on the next start. This gives at-least-once processing.
- **Retries.** A failing job goes back to the queue until it reaches 3 attempts, then it is marked `failed`. A crash counts as an attempt, so a job that always crashes the worker cannot loop forever.
- **Raw input is short-lived.** The original text is deleted as soon as a job succeeds. For `failed` jobs it stays until the retention cleanup removes the whole record. Finished jobs are deleted after `JOB_RETENTION_HOURS` (cleanup runs at worker start and every 10 minutes).
- **No PII in logs.** Logs are JSON lines on stdout and contain job ids, statuses, attempt counts and durations, never the input or result text. A test checks this. Health check errors return a generic message; details go to the log only.
- **Migrations are versioned.** Alembic owns the schema. In Kubernetes, migrations run as a separate Job instead of at API start-up, so several API replicas cannot race each other.
- **Constant-time API key check.** The key is compared with `secrets.compare_digest`.

## Known limitations

- **Addresses are not masked.** Only the formats listed above are detected. A format the regexes do not recognise (for example a TCKN written with spaces) passes through silently.
- **Name detection is a general-purpose model and has not been measured.** In manual tests it found most names, including ASCII and lower-case spellings, but it can split a first and last name into two entities and drop the low-confidence one: `Ayşe Yılmaz` was masked as `[PERSON] Yılmaz`. A proper evaluation on synthetic Turkish names is still to do.
- **Results may still contain personal data.** Whatever the regexes and the model miss stays in `result_text`, which is kept for the retention period.
- **Redis has no persistent volume in Kubernetes.** If the pod restarts, queued ids are lost and jobs that are `queued` in PostgreSQL can stay stuck, because nothing re-enqueues them yet.
- **Single worker assumed.** Startup recovery requeues everything in the processing list, which would steal in-flight jobs from a second worker.
- **Shared API key only.** There is no per-user authentication, no rate limiting and no TLS in this repository. `/docs` is public.
- **Not everything is unit tested.** The Redis side of the worker (queue moves and recovery) was verified by hand, not by automated tests.
- **Kubernetes setup is a local exercise.** PostgreSQL runs as a single-replica Deployment without backups, Secrets are only base64-encoded, the worker image is not pulled from the registry and the cluster is not updated automatically.

## Roadmap

- Evaluate name masking with synthetic `tr_TR` data and tune the confidence threshold and neighbouring-entity handling
- Re-enqueue stale `queued` jobs; give Redis a persistent volume
- Pull the worker image from GHCR and run NER in the cluster with a persistent model volume
- Automate deployment after a successful publish

## Project layout

```
app/                FastAPI app, worker, masking, NER, models, config, logging
migrations/         Alembic migrations
k8s/                Kubernetes manifests
tests/              pytest suite
.github/workflows/  CI pipeline
Dockerfile          API image
Dockerfile.worker   Worker image (includes PyTorch)
docker-compose.yml  Local stack: api, worker, postgres, redis
```

## License

No license has been chosen yet.