# Deploy the synthetic demo to GCP

The manual **Deploy synthetic demo to GCP** workflow builds Linux images in
GitHub Actions, publishes commit-tagged images to Artifact Registry, runs a
migration and seed job, and deploys the web container and API sidecar as a
Cloud Run service. A Cloud Run worker pool runs the Redis expiry worker.
[Cloud Run containers](https://docs.cloud.google.com/run/docs/configuring/services/containers) · [Worker pools](https://docs.cloud.google.com/run/docs/managing/workerpools)

Use a dedicated GCP project or isolated demo database. Enable the Cloud Run,
Artifact Registry, Secret Manager and IAM Credentials APIs. Create a regional
Docker repository, a VPC and subnet in the selected region, PostgreSQL 16 with
pgvector available, and reachable Redis. The database role needs to apply
Alembic migrations and create extensions as required. The workflow uses port
5432 and private VPC egress for both backends. Use Redis authentication and
TLS where supported through `REDIS_URL`.

Configure the GitHub Actions environment `gcp-demo` with these values.

| Setting | Values |
| --- | --- |
| GitHub Actions secrets | `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_DEPLOY_SERVICE_ACCOUNT` |
| Project and networking variables | `GCP_PROJECT`, `GCP_REGION`, `GCP_ARTIFACT_REPOSITORY`, `GCP_VPC_NETWORK`, `GCP_VPC_SUBNET` |
| Runtime variables | `GCP_RUNTIME_SERVICE_ACCOUNT`, `GCP_POSTGRES_HOST`, `GCP_POSTGRES_USER`, `GCP_POSTGRES_DB` |
| Secret Manager name variables | `GCP_POSTGRES_SECRET`, `GCP_REDIS_URL_SECRET`, `GCP_AUTH_JWT_SECRET` |

Restrict Workload Identity Federation to the intended GitHub repository and
`main` deployment context. Grant the deploy identity Artifact Registry Writer,
permission to deploy and execute Cloud Run resources, and permission to act as
the runtime service account. Grant the runtime identity Secret Manager Secret
Accessor on the three runtime secrets. Store the database password, Redis URL
and a randomly generated JWT signing secret of at least 32 characters in
Secret Manager.
[Google Cloud authentication for GitHub Actions](https://github.com/google-github-actions/auth)

Dispatch the workflow from `main` when the environment is ready. The main
service exposes the web container. Next.js reaches the FastAPI sidecar over
loopback, and only the worker and backend containers connect to the databases.
Review the migration job and Cloud Run worker logs, then run the account, cited
study and timed practice workflows. The hosted demo uses original fixtures.
Local real models and optional voice dependencies are described in the
[development guide](local-development.md). Cloud deployment remains unverified.
