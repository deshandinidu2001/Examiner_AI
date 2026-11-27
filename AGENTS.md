# Examiner AI

Examiner AI is a Sinhala and English exam-prep system for school students.
Students will practise past papers under server-controlled timers.
Grading will use answer keys and marking schemes, with textbook page references for missed points.
The portfolio should show tested workflows and measured results with reproducible evaluation commands.

## Repository and data policy

- Work directly on `main` in this Git repository. Use the existing `origin`. Do one local commit per requested step, then wait for the user to say `next`.
- `RAW_DATA_IN_GIT = no`. Treat `History/` and `Science/` as read-only. Keep them out of Git along with `data/`, credentials, model weights, and generated build files. Track code, configuration templates, documentation, and synthetic or original fixtures.
- `PUSH_AFTER_COMMIT = no`. Push only when explicitly requested. Preserve Git history, branches, tags, and remotes.
- Stage the intended changes, run Ruff, ESLint, tests, and `scripts/check_repo_hygiene.py`, and fix failures before committing. The size limit is 50,000,000 bytes.
- Put local credentials in `.env` and manual real-LLM evaluation credentials in GitHub Actions secrets. CI uses offline tests and synthetic data. Use FakeLLM and fake embeddings when those interfaces arrive.
- Review stops after step 3 (data inventory), step 4 (extraction quality), and step 7 (both parse review reports). See [the data policy](docs/data-policy.md) for historical PDFs.

## Data layout

Step 0 used file names, sizes, and extensions. Classification below follows names and paths.

| Subject | Paper and scheme folders | Textbooks | Total |
| --- | --- | --- | --- |
| History | `History/2023/` through `History/2025/`, 3 paper and 3 answer PDFs | 2 Sinhala-medium PDFs under `History/Text Book/` | 8 PDFs, 59,289,866 bytes |
| Science | `Science/2020/` through `Science/2025/`, 6 paper and 6 answer PDFs | 2 Sinhala-medium PDFs under `Science/Text Book/` | 14 PDFs, 121,942,167 bytes |

- Year folders contain `YYYY_paper.pdf` and `YYYY_answer.pdf`. Textbook files follow `Grade <10 or 11> <subject> Sinhala Medium.pdf`.
- At Step 0, Git tracked all 22 local documents. The working tree was clean, the repository contained a 149.79 MiB object pack, and no tracked file exceeded 50 MB.
- The ingestion design supports any subject represented in the database and configured with a source folder. Confirm actual document type and language during ingestion.

## Architecture

- `apps/api/app/main.py` serves the typed `GET /health` liveness route. `apps/api/tests/` holds API and repository-guard tests. `apps/web/` is the Next.js App Router web application and currently serves a bilingual preview.
- `docker-compose.yml` runs PostgreSQL with pgvector available and Redis. Both services bind to loopback in local development. The API and web processes run on the host.
- `apps/api/app/db/` contains database configuration and the SQLAlchemy base. `apps/api/app/models/` contains content, exam, and usage models. Alembic in `apps/api/migrations/` is the schema entry point. See the [schema ERD](docs/schema.md).
- Planned ingestion reads local PDFs and writes document and page records to PostgreSQL and derived artifacts to `data/`. Retrieval will query the textbook index and return cited pages. The API will manage exam deadlines, grading, attempts, and progress. ARQ will use Redis for expiry jobs.
- Planned API packages under `apps/api/app/` are `core`, `db`, `models`, `schemas`, `routers`, `services`, `ingest`, `retrieval`, `grading`, `exam`, `agent`, `guardrails`, `voice`, and `llm`.
- `scripts/` holds tooling. `evals/datasets/`, `evals/reports/`, `experiments/finetune/`, and `sample_data/` reserve space for evaluation, experiments, and original demo materials. `docs/` holds repository and design documentation. `.github/workflows/` holds CI.

## Tech stack

| Area | Versions and components |
| --- | --- |
| API | Python 3.11+ (CI on 3.11), FastAPI 0.165, Pydantic 2, Uvicorn |
| Checks | Ruff, pytest 8–9, pytest-socket 0.8, ESLint 9, Node test runner via tsx 4 |
| Web | Node.js 20.19+ (CI on 22), Next.js 16, React 19, TypeScript 5.9, Tailwind CSS 4, local Noto Sans Sinhala |
| Data services | PostgreSQL 16 via `pgvector/pgvector:pg16`, SQLAlchemy 2.0, Alembic 1.x, Psycopg 3, pgvector Python 0.x, Redis 7.4, Docker Compose |
| Planned backend | ARQ, provider-agnostic LLM adapter, LangGraph |
| Planned indexing | PyMuPDF, Tesseract `sin+eng` or PaddleOCR, BAAI/bge-m3, Postgres `simple` full-text search, reciprocal rank fusion, bge-reranker-v2-m3 |
| Planned web and operations | react-pdf, Ragas, scikit-learn, pandas, Langfuse or OpenTelemetry, Silero VAD, faster-whisper, pluggable TTS, Locust, MLflow |

## Commands

Run from the repository root in PowerShell. Start the API and web app in separate terminals.

| Task | PowerShell |
| --- | --- |
| Create the local env file if needed | `if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }` |
| Install the API and checks | `py -3 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -e '.[dev]'` |
| Start the data services | `docker compose up -d --wait` |
| Apply and check schema | `.\.venv\Scripts\python.exe -m alembic upgrade head`, then `.\.venv\Scripts\python.exe -m alembic check` |
| Run database integration tests | `.\.venv\Scripts\python.exe -m pytest --run-postgres` |
| Install web dependencies | `npm.cmd --prefix apps/web ci --no-audit` |
| Start the API | `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload` |
| Start the web app | `$env:NEXT_TELEMETRY_DISABLED = '1'`, then `npm.cmd --prefix apps/web run dev` |
| Check API liveness | `Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health'` |
| Run tests | `.\.venv\Scripts\python.exe -m pytest` and `npm.cmd --prefix apps/web test` |
| Run lint | `.\.venv\Scripts\python.exe -m ruff check .` and `npm.cmd --prefix apps/web run lint` |
| Check Git hygiene | `.\.venv\Scripts\python.exe scripts/check_repo_hygiene.py` |
| Build the web app | `$env:NEXT_TELEMETRY_DISABLED = '1'`, then `npm.cmd --prefix apps/web run build` |
| Run the worker | Planned for step 10 |
| Run evaluation | Smoke eval planned for step 8. Full harness planned for step 16 |
| Run ingestion | Inventory entry point planned for step 3 |

## Conventions

- Use Python type hints, small functions, pathlib, Ruff, and pytest. Use TypeScript in strict mode and ESLint for web code.
- Public API routes use Pydantic schemas. Validate inputs and uploads, use parameterized queries and a CORS allow-list when browser calls are introduced, and keep secrets outside source code.
- Support Sinhala and English. Use `si`, `en`, and `mixed` for text detection. Apply Unicode NFC to ingested and user-entered text, preserve zero-width joiners, and split at grapheme boundaries. Use token-aware chunk sizes and budgets.
- Use structured logging with redaction. Return actionable validation errors. Avoid logging student answers, private document text, or credentials.
- Add offline tests for each module and cover Sinhala wherever text is involved. Use only synthetic or original test data. Mark metrics pending until a reproducible run exists.
- Change the schema with Alembic revisions. Review the generated SQL and run the empty-database migration tests against Compose PostgreSQL.
- Use the prescribed Conventional Commit message for each step. Update this file in the same commit. Record new requests as planned, then update the feature registry, decisions, commands, architecture, and changelog as work advances. Move long details into `docs/`.

## Feature registry

| ID | Feature | Status | Commit number |
| --- | --- | --- | --- |
| A | Per-subject upload and inventory, Sinhala/English extraction and OCR, question and marking-scheme parsing, topic review, textbook chapter and page indexing | partial | 2–7 |
| B | Cross-language search, cited answers and PDF viewer, confidence refusal, subject/topic filters, multi-turn query rewriting | partial | 2, 8, 9, 14 |
| C | Timed MCQ, essay and full papers, topic/year/lecture practice, source-grounded generated questions | partial | 2, 10, 11, 13 |
| D | Server deadlines, total/per-question timer modes, lock/warn expiry, navigation and flags, setup validation, autosave, resume and auto-submit | partial | 2, 10, 11 |
| E | MCQ key and evidence-checked rubric grading, feedback and topic accuracy, textbook locators, handwritten OCR | partial | 2, 10, 12 |
| F | LangGraph tutor with textbook search, question retrieval/generation, grading and progress tools | planned | 15 |
| G | Redis rolling memory, Postgres weak-topic profile, attempt history and progress dashboard | partial | 2, 10, 12, 14 |
| H | Streaming voice tutor with mic, VAD, STT/LLM/TTS, barge-in and latency metrics | planned | 18 |
| I | Prompt-injection defense, PII redaction, out-of-scope refusal and groundedness check | planned | 12, 14 |
| J | Scaffold, hygiene and CI checks, language-split evaluation and regression gate, tracing, gateway/costs, fine-tuning, deployment and load tests | partial | 1, 2, 16, 17, 19, 20 |
| K | JWT accounts and roles, usage limits, responsive bilingual web UI and streaming | partial | 1, 2, 9, 11 |
| DB | PostgreSQL models, pgvector and keyword indexes, migration, bilingual seeds, and schema ERD | done | 2 |

## Decisions

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-11-28 | Treat `*_paper.pdf` as a candidate paper, `*_answer.pdf` as a candidate marking scheme, and `Text Book/` as candidate textbooks | Both subjects follow these path patterns. Inventory will verify the classification. |
| 2026-11-28 | Run the API and web on the host with Compose for PostgreSQL and Redis | Keeps the foundation focused on local development. Container application images are scheduled for step 20. |
| 2026-11-28 | Bind PostgreSQL and Redis to loopback with defaults 55432 and 56379 | Keeps the development services local and avoids common default-port conflicts. |
| 2026-11-28 | Bundle Noto Sans Sinhala through Fontsource | Lets builds and browser rendering use local assets after installing dependencies. |
| 2026-11-28 | Disable Next.js agent file generation | Keeps this repository's root brief authoritative for web work. |
| 2026-11-28 | Use repository-relative document paths as record keys and index SHA-256 by subject | Keeps separate records for paths that may reuse the same bytes. |
| 2026-11-28 | Store 1,024-dimensional embeddings with a cosine HNSW index and generated `simple` tsvectors with a GIN index | Matches BGE-M3 and supports hybrid search when retrieval is added. |
| 2026-11-28 | Run PostgreSQL integration tests on disposable databases when explicitly selected | Verifies production DDL and UTF-8 storage while the default CI suite uses offline migration SQL and synthetic fixtures. |

## Known issues and limits

- The web page is a scaffold. The API exposes process liveness. Use Alembic and the database integration suite to check schema readiness.
- npm reports ESLint 9 as unsupported. The Next.js lint config's React, import, and accessibility plugins currently declare ESLint 9 peer compatibility.
- Sinhala legacy-font extraction, OCR accuracy, and Sinhala speech recognition/synthesis quality await evaluation with suitable inputs.
- Project quality, latency, and grading metrics await the corresponding evaluation scripts and real runs.
- The original commit retains raw PDFs. See the [data policy](docs/data-policy.md) before making the repository public.

## Change log

| Commit | Message | Date | Summary |
| --- | --- | --- | --- |
| 1 | chore: scaffold monorepo, AGENTS.md, repo policy, Docker Compose, CI skeleton | 2026-11-28 | Added the health API, bilingual web scaffold, local data services, and offline checks. Removed 22 PDFs from tracking and documented the data policy. |
| 2 | feat(db): schema, models, migrations | 2026-11-28 | Added 14 PostgreSQL models, revision 0001, bilingual subjects, vector and full-text indexes, migration tests, and the schema ERD. |
