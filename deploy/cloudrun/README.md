# Deploying InvestEdge to Google Cloud Run

The API is deployed by `.github/workflows/backend-ci.yml` on every push to `main` that passes lint, mypy (strict),
tests (coverage gate), the eval gate and the Docker build. Authentication uses Workload Identity Federation: GitHub's
OIDC token is exchanged for short-lived credentials, so no service-account JSON key exists anywhere.

**Status:** the workflow and these commands have not been run against a real GCP project. Treat the first deploy as a
test, and watch the `deploy` job.

## What must exist first

| Piece | Notes |
|---|---|
| Cloud SQL for PostgreSQL 15+ | Needs the `vector` extension (`CREATE EXTENSION vector`). Run `alembic upgrade head` once from a trusted machine or Cloud Run job before the first deploy. |
| Memorystore (Redis) or any Redis 6+ | Required in production: rate limiting, LLM budget counters and the Arq queue. |
| Supabase project | Auth + row-level security. Apply `backend/db/supabase_schema.sql`. |
| Artifact Registry (Docker) repo | The workflow pushes `investedge-api:<git sha>`. |
| Secret Manager secrets | `GROQ_API_KEY` (and optionally `GEMINI_API_KEY` for the fallback; add it to the `secrets:` list in `backend-ci.yml` once it exists), `DATABASE_URL`, `REDIS_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `BROKER_TOKEN_KEY`, `UPSTOX_ACCESS_TOKEN`, `SENTRY_DSN` (can be empty). |
| A licensed market-data credential | Upstox or Angel. Production refuses to start without one; yfinance is development-only. |

The service refuses to boot in production when a required variable is missing (`config.validate_for_startup`).

## Workload Identity Federation (one-time)

```bash
PROJECT_ID=...; PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')
REPO=AB-1817/InvestEdge   # owner/name allowed to deploy

gcloud iam service-accounts create gh-deployer
SA=gh-deployer@$PROJECT_ID.iam.gserviceaccount.com
for role in roles/run.admin roles/artifactregistry.writer roles/iam.serviceAccountUser; do
  gcloud projects add-iam-policy-binding $PROJECT_ID --member=serviceAccount:$SA --role=$role
done

gcloud iam workload-identity-pools create github --location=global
gcloud iam workload-identity-pools providers create-oidc github-oidc --location=global \
  --workload-identity-pool=github --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping=google.subject=assertion.sub,attribute.repository=assertion.repository \
  --attribute-condition="assertion.repository=='$REPO'"
gcloud iam service-accounts add-iam-policy-binding $SA --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO"
```

The runtime service account also needs `roles/secretmanager.secretAccessor` on the secrets above.

## GitHub repository variables (Settings, Variables; none are secret)

`GCP_PROJECT_ID`, `GCP_REGION`, `GCP_AR_REPO`, `GCP_CLOUD_RUN_SERVICE`, `GCP_SERVICE_ACCOUNT`,
`GCP_WIF_PROVIDER` (`projects/<number>/locations/global/workloadIdentityPools/github/providers/github-oidc`),
`CORS_ORIGINS`. The deploy job is skipped (visibly) while `GCP_WIF_PROVIDER` is unset. Create a `production`
environment to add required reviewers.

## Not covered by the workflow

- **Arq worker** (RAG ingestion, background jobs) is a separate Cloud Run service or job running the same image with
  command `python -m arq jobs.WorkerSettings`. It is not deployed automatically.
- **Migrations** are not run on deploy. Run `alembic upgrade head` against the production database first.
- **Embedding model** is baked into the image (`/opt/models`), so cold starts do not download it.
- **Telemetry** is optional: set `SENTRY_DSN` and/or `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`. Startup logs state which are on.
