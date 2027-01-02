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
- Inventory matches a local source folder to each registered subject slug case-insensitively. The first run found 9 papers, 9 schemes, and 4 textbooks. Five files were classified as Sinhala, and 17 have unconfirmed language. Two checksum groups cross the Science 2022 and 2023 labels. See the [inventory review](docs/data-inventory.md).
- Extraction processed 1,509 pages across the 22 PDFs. The quality report lists 43 pages below 0.55, including 27 from History and 16 from Science. A full rerun reused all 1,509 checkpoints.
- The four textbooks produced 2,705 BGE-M3 vectors across 1,187 pages with text. Four pages had empty extraction results. The final CUDA rerun made zero chunk changes and generated zero new vectors.
- The initial local MCQ run saved 168 of 240 questions across three History and three Science papers. It held 72 items for source review.
- The audited MCQ rerun saved all 240 questions across the six matched papers. Original PDF pages supply wording and diagrams where OCR is incomplete. Four Science questions use the marking schemes’ alternate or all-option keys.
- The local Part II run saved 26 essay and structured parts across six partial papers, with seven balanced rubrics. Chapter indexing yielded 55 topic candidates. The topic rule assigned 72 of 194 MCQ and essay questions and left 122 unassigned for review.

## Architecture

- Tuition teachers use a dedicated account role and sign-in session. Staff sessions have portal-specific refresh cookies and are checked against the account's current role. Existing content operators keep their sign-in during the transition to the separate console. See the [subscription and tuition rollout](docs/subscriptions-and-tuition.md).

- The second assessment release brings booklet Mark Recovery, unseen skill retests, subject-specific drills, History map practice, offline revision, and Grade 10/11 term practice with ICT. Booklet recovery checks the original paper and marking scheme before offering an independent comparison of a confirmed transcript and rewrite. Students can read an uploaded scan into the transcription field, edit it, and print a saved comparison for teacher review.

- Learn Lessons and My Study Plan reuse the chapter index, exam marking services and textbook viewer. The planner retains completed tasks when rebalancing and schedules daily revision from missed MCQs. The [workflow guide](docs/learning-workflows.md) covers the student routes, publishing and pilot readiness.

- Science 2025 Part II opens an authenticated Word question pane with figures and tables beside the numbered answer booklet. The original-paper viewer opens on the selected question's page. Unfilled template labels are skipped in essay review and existing free-form drafts stay editable.

- The 2025 Science Part I question pane reads the local Word transcription and validates 40 questions with four ordered choices each. Six figures are cropped from the checksum-verified original PDF, including question 29's energy diagram. Students can open the original question while answering. The Word file stays under the ignored `Science/2025/` directory. Grading uses the existing option IDs and marking key.

- Student routes require subject context, resume filters by subject, and PDF text search scans pages on demand. Synthetic fixtures exercise both languages and generated MCQ submission.

- The illustrated library uses session-authorized schemes, language and year filters, fullscreen and page jump. Admin separates grade-aware uploads and processing.

- Subject reports page through saved attempts, isolate provisional and AI scores and compare matching questions and denominators.

- Submitted results provide answer positions, elapsed time, score filters, separate booklet estimates and independent retries.

- Model MCQs use the server gateway, literal excerpt checks and an independent validation pass. Only accepted item IDs enter practice.

- Chapter counts and sessions share one question selection function that deduplicates source checksums and excludes uncertain text matches.

- The grade picker resolves textbook contents by subject and current document checksum. Chapter names and sections come from indexed textbooks.

- The booklet keeps optional numbered answers, counts words, previews scanned pages before insertion and supports zoomable map drawing with shapes and erasing.

- Exams use a compact timer strip, four-option original paper view, zoom controls and unanswered count before submission.

- Paper Practice derives selectable years, question totals and combined durations from matching paper documents. The server controls timing.

- Study Desk uses scoped chat IDs and a responsive reference pane. Markdown rendering excludes embedded links and images.

- Six illustrated activities share one choice component and retain the subject path.

- Subject cards use a local watercolor atlas and a fallback sketch. Resume is offered inside matching Paper Practice.

- Login and registration share an illustrated bilingual form with password checks and internal return paths.

- `AppHeader` shows the brand on Subjects and one contextual back action elsewhere. Subject activities return to the selected subject. The account disclosure contains the signed-in email, authorized Admin access and sign-out. The language picker remains available at all widths.

- The web shell reads paths through `app/lib/navigation.ts`. The subject index lives at `/subjects/{slug}` with `study`, `papers`, `mcqs`, `progress`, `library`, and `lessons` destinations. The running exam uses `/practice` with server-backed session restoration.
- Subjects opens after sign-in at the root. The bilingual catalogue reads `/subjects`. The authenticated `GET /exam/resume` checks ownership and deadlines before offering a session through the existing exam viewer.

- Matched Part II sessions store a single validated Tiptap answer document separately from the parsed question bank. The session owns the booklet, paper references and review. [Part II guide](docs/answer-booklets.md)

- `apps/api/app/main.py` serves the typed `GET /health` liveness route. `apps/api/tests/` holds API and repository-guard tests. `apps/web/` is the Next.js App Router web application and currently serves a bilingual preview.
- `docker-compose.yml` runs PostgreSQL with pgvector available and Redis. Both services bind to loopback in local development. The API and web processes run on the host.
- `apps/api/app/db/` contains database configuration and the SQLAlchemy base. `apps/api/app/models/` contains content, exam, and usage models. Alembic in `apps/api/migrations/` is the schema entry point. See the [schema ERD](docs/schema.md).
- `apps/api/app/ingest/` inventories local files and samples PDF text for metadata. It upserts `documents` in PostgreSQL, writes the local manifest to `data/`, and produces a filename and metadata review report in `docs/`.
- Page extraction reads embedded Unicode with PyMuPDF, uses Tesseract for scans and suspect text, and stores NFC page text and extraction metadata in PostgreSQL. Complete documents export to ignored `data/extracted/`. The [quality report](docs/extraction-quality.md) contains review page numbers and metrics.
- Textbook indexing reads current `document_pages`, splits them by heading or token window, and checkpoints dense vectors in `textbook_chunks`. Model files live under ignored `models/bge-m3/`. CLI spot checks print PDF and printed page references.
- The MCQ importer pairs extracted paper and scheme documents, reads ordered options and keyed answers, and stores the source page, raw block, and parse confidence. It applies local corrections, supports a source-checked loopback Ollama fallback, and writes metadata-only review reports.
- Essay ingestion shares the extracted-document pairing and lock. It imports marked Part II questions, stores rubrics with matching totals, and tags MCQ and essay questions using subject textbook chapters. Local rubric and topic corrections are applied on rerun.
- The study service queries pgvector and the textbook full-text index, fuses both rankings, and reranks candidates. `POST /ask` streams the quote-checked answer and structured citations.
- The exam API stores total and per-question deadlines, navigation, flags, and autosaved responses in PostgreSQL. Session changes use a row lock. Redis and ARQ schedule expiry and sweep overdue exams. Submission creates an attempt and grades MCQs against the answer key.
- The web shell forwards same-origin requests through Next.js. The API verifies short-lived JWTs, rotates opaque refresh cookies, checks administrator roles, and counts study requests per UTC day. Textbook PDF downloads require an authenticated account.
- The Practice tab displays paper setup, a question palette, server-backed countdowns, the Sinhala essay editor, and results. Session IDs restore the exam after refresh. The editor autosaves every 12 seconds and before navigation or submission.
- Essay grading uses structured judgments from local Ollama. It verifies literal answer evidence and saves rubric marks once per submitted response. Missed points can receive a textbook locator. The editor can populate an editable draft from a PNG or JPEG using Tesseract.
- Practice can filter eligible questions by year, textbook topic, lecture phrase, or question origin. The generator verifies its model answer and rubric excerpts against an indexed textbook passage before saving a question with its source page.
- Study requests use injection checks, a school-scope classifier, and a groundedness check before streaming. Redis keeps account-scoped recent turns and a rolling summary for query rewriting. PostgreSQL accumulates topic scores from graded attempts for the subject progress report.
- LangGraph routes tutor requests to five scoped tools. The graph limits tool calls, reuses existing services, and streams tool events with findings and citations. [Tutor graph](docs/tutor-graph.md)
- CI compares synthetic retrieval, grading, and guardrail metrics by language. A manual workflow runs Ragas on the original fixtures with provider credentials.
- Study, tutor, generation, and grading requests use a shared Redis model gateway. OpenTelemetry spans and JSON latency samples cover retrieval and model stages. Ollama token counts and configured estimated cost are stored in PostgreSQL. [Observability](docs/observability.md)
- The study desk can stream microphone frames to an authenticated WebSocket. Silero marks utterances, faster-whisper transcribes them, and the API streams verified study answers to a browser TTS adapter. [Voice latency and WER](docs/voice-latency.md)
- The local LoRA experiment exports selected reviewed essay attempts, groups by question text, and compares prompted base and adapter MAE and kappa by language. [LoRA experiment](experiments/finetune/README.md)
- The isolated Docker demo seeds original bilingual textbook pages, MCQs and essays. A manual GitHub Actions workflow targets Cloud Run and a worker pool. [Deployment](docs/deployment-gcp.md)
- The workspace reserves the header height when fitting chat and split examination panes. Study content stacks on phones. The textbook viewer opens in a keyboard-accessible dialog.
- Study Desk displays streamed chat turns with subject and topic selection in its composer. An English search with weak evidence can retry in Sinhala under the same filters. The Library lists authenticated textbook and past-paper PDFs with subject filters and page navigation. Recent study citations are stored with the Redis conversation.
- Admin creates bilingual subjects and accepts private PDFs. The ARQ worker extracts PDF text, indexes textbooks, and imports questions for uniquely matched paper-and-scheme pairs. The panel reports accepted question counts and supports optional Gemini transcription for unresolved MCQ excerpts.
- Planned API packages under `apps/api/app/` are `core`, `db`, `models`, `schemas`, `routers`, `services`, `ingest`, `retrieval`, `grading`, `exam`, `agent`, `guardrails`, `voice`, and `llm`.
- `scripts/` holds tooling. `evals/datasets/`, `evals/reports/`, `experiments/finetune/`, and `sample_data/` reserve space for evaluation, experiments, and original demo materials. `docs/` holds repository and design documentation. `.github/workflows/` holds CI.

## Tech stack

| Area | Versions and components |
| --- | --- |
| API | Python 3.11+ (CI on 3.11), FastAPI 0.165, Pydantic 2, Uvicorn |
| Checks | Ruff, pytest 8–9, pytest-socket 0.8, ESLint 9, Node test runner via tsx 4 |
| Web | Node.js 22.13+ (CI on 22), Next.js 16, React 19, TypeScript 5.9, Tailwind CSS 4, local Noto Sans Sinhala |
| Data services | PostgreSQL 16 via `pgvector/pgvector:pg16`, SQLAlchemy 2.0, Alembic 1.x, Psycopg 3, pgvector Python 0.x, Redis 7.4, Docker Compose |
| Inventory and extraction | PyMuPDF 1.28, Tesseract 5 `sin+eng`, Python SHA-256 for content identity |
| Exam jobs | ARQ 0.28, Redis, PostgreSQL |
| Tutor | LangGraph 1.x, structured LLM adapter |
| Textbook indexing | BAAI/bge-m3, Transformers 4.57, PyTorch 2.14, pgvector, PostgreSQL `simple` full-text search |
| MCQ parsing | Python regex, Pydantic, PyYAML, optional local Ollama structured output |
| Study Q&A | PostgreSQL vectors and keyword search, reciprocal rank fusion, BGE reranker, Ollama, server-sent events |
| Accounts and viewer | PyJWT, Argon2id via pwdlib, HttpOnly refresh cookie, react-pdf |
| Planned retrieval | Reciprocal rank fusion and bge-reranker-v2-m3 |
| Planned web and operations | react-pdf, Ragas, scikit-learn, pandas, Langfuse or OpenTelemetry, Silero VAD, faster-whisper, pluggable TTS, Locust, MLflow |

## Commands

Run the redesign checks with `npm.cmd --prefix apps/web run test:e2e` and `.\.venv\Scripts\python.exe -m pytest --run-postgres`. Set `EXAMINER_E2E_URL` to the production server and `EXAMINER_PREVIEW=1` to capture synthetic desktop and mobile previews under ignored `data/`.


Run from the repository root in PowerShell. The [Docker demo](README.md#run-the-demo) starts both apps and seeds the sample corpus. For private local development, start the API and web app in separate terminals.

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
| Run the worker | `.\.venv\Scripts\arq.exe app.exam.worker.WorkerSettings` |
| Check account controls and contextual navigation | `npm.cmd --prefix apps/web run test:e2e -- -g "contextual header|admin adds|subject routes|direct subject"` |
| Check subject routes and sign-in | `npm.cmd --prefix apps/web run test:e2e -- -g "direct subject|subject routes|Subjects opens"` |
| Check the Subjects home and resume flow | `npm.cmd --prefix apps/web run test:e2e -- -g "Subjects|catalogue|admin adds|Sinhala composer"` |
| Run browser smoke tests | `npm.cmd --prefix apps/web run test:e2e` after installing Playwright Chromium |
| Check Part II submission and review | `.\.venv\Scripts\python.exe -m pytest --run-postgres -k booklet` and `npm.cmd --prefix apps/web run test:e2e -- -g "Part II"` |
| Grade a submitted essay | `POST /sessions/{id}/grade` or use the Practice results screen. See [essay grading](docs/local-development.md#grade-essay-answers). |
| Generate a textbook question | `POST /practice/generate` with a subject, or use MCQ Practice → grade → topic → Model MCQs for a verified set. See [practice modes](docs/local-development.md#choose-and-generate-practice-questions). |
| View study history and progress | `GET /study/history/{conversation_id}` and `GET /progress` with an access token. |
| Use the tutor | Select Tutor mode in Study or call `POST /agent/chat`. |
| Run evaluation | `.\.venv\Scripts\python.exe -X utf8 -m evals.runner --check` |
| Seed the demo | `docker compose --env-file .env.demo -f compose.prod.yml run --rm migrate` |
| Query the study API | Send `POST /ask` with `question`, optional `subject`, and optional `language`. See [setup](docs/local-development.md#ask-a-textbook-question). |
| Configure local accounts | Set `AUTH_JWT_SECRET` in the ignored `.env`, apply Alembic head, and open the web app. See [account setup](docs/local-development.md#configure-accounts). |
| Provision a tuition teacher | Apply Alembic head, then run `.\.venv\Scripts\python.exe -m app.teacher_account 'teacher@example.com' --language si` from an interactive terminal. |
| Inventory and register documents | `.\.venv\Scripts\python.exe -X utf8 -m app.ingest.inventory` |
| Run extraction and OCR | `.\.venv\Scripts\python.exe -X utf8 -m app.ingest.extract` after `alembic upgrade head` and `tesseract --list-langs` |
| Build the textbook index | `.\.venv\Scripts\python.exe -X utf8 -m app.ingest.index_textbooks` after migration and [model setup](docs/local-development.md#index-extracted-textbooks) |
| Sample the textbook index | `.\.venv\Scripts\python.exe -X utf8 -m app.ingest.index_textbooks --spot-check` |
| Import MCQs and marking keys | `.\.venv\Scripts\python.exe -X utf8 -m app.ingest.parse_mcq` after `alembic upgrade head`. See [MCQ import and corrections](docs/local-development.md#parse-mcq-papers-and-answer-keys). |
| Import essay parts, rubrics, and topics | `.\.venv\Scripts\python.exe -X utf8 -m app.ingest.parse_essay` after `alembic upgrade head`. See [essay import and corrections](docs/local-development.md#parse-essay-papers-rubrics-and-topics). |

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
| D | Server deadlines, total/per-question timer modes, lock/warn expiry, navigation and flags, setup validation, autosave, resume and auto-submit | done | 2, 10, 11 |
| E | MCQ key and evidence-checked rubric grading, feedback and topic accuracy, textbook locators, handwritten OCR | partial | 2, 10, 12 |
| F | LangGraph tutor with textbook search, question retrieval/generation, grading and progress tools | done | 15 |
| G | Redis rolling memory, Postgres weak-topic profile, attempt history and subject progress report | done | 2, 10, 12, 14 |
| H | Streaming voice tutor with mic, VAD, STT/LLM/TTS, barge-in and latency metrics | partial | 18 |
| I | Prompt-injection defense, PII redaction, out-of-scope refusal and groundedness check | done | 12, 14 |
| J | Scaffold, hygiene and CI checks, language-split evaluation and regression gate, tracing, gateway/costs, fine-tuning scripts, demo deployment workflow and load tests | done | 1, 2, 16, 17, 19, 20 |
| K | JWT accounts and roles, usage limits, responsive bilingual web UI and streaming | partial | 1, 2, 9, 11 |
| DB | PostgreSQL models, pgvector and keyword indexes, migration, bilingual seeds, and schema ERD | done | 2 |
| A1 | Read-only file discovery, content sampling, SHA-256 manifest, document registration, and inventory review report | done | 3 |
| A2 | Page extraction, Sinhala/English OCR fallback, checkpoints, private text export, and quality review | done | 4 |
| A3 | Grapheme-safe textbook chunks, page references, batched BGE-M3 indexing, and spot checks | done | 5 |
| A4 | MCQ option and key parsing, local corrections, structured fallback, and per-subject review | partial | 6 |
| A5 | Marked essay parts, balanced rubrics, chapter-based question topics, and review reports | partial | 7 |
| B1 | Hybrid retrieval, reranking, subject filters, quote-checked citations, and bilingual offline smoke cases | done | 8 |
| K1 | Login and registration, JWT access, rotating refresh, roles, study quota, and bilingual citation viewer | done | 9 |
| D1 | Server timers, session resume, answer and flag persistence, expiry jobs, and keyed MCQ results | done | 10 |
| D2 | Bilingual practice setup, MCQ palette, essay entry and autosave, and results on the web | done | 11 |
| E1 | Evidence-checked essays, stored rubric scores, textbook locators, and image upload OCR | done | 12 |
| C1 | Topic, year, source, and lecture practice with textbook-grounded generated essays | done | 13 |
| K2 | Full-screen bilingual sign-in and study, practice, and progress workspace | done | 21 |
| K3 | Subject-filtered study chat and authenticated textbook and past-paper library | done | 22 |

| D3 | Selected paper year shown during timed practice | done | 23 |

| D4 | Forty keyed questions for each of six audited papers, original-choice PDF fallback, and alternate verified answers | done | 24 |

| A6 | Explicit, source-checked Gemini OCR fallback for MCQ import | done | 25 |

| A7 | Admin-only bilingual subjects, private uploads, and queued document processing | done | 26 |
| K4 | Bilingual Admin panel for subjects, PDF uploads and background import results | done | 27 |
| K5 | Collapsible sidebar with navigation, language and sign-out | replaced in 44 | 28 |
| K6 | Viewport-fitted PDF pages with a fit-width control | done | 29 |
| D4 | Side-by-side MCQ paper and answer workspace | done | 30 |
| K7 | Selectable Gemini models for Study Desk, Tutor and essay generation | done | 31 |
| E2 | Missed MCQ review with textbook quotes and essay paper beside the editor | done | 31 |
| E3 | Gemini topic, chapter and section for missed MCQs, including scan-only questions | done | 32 |
| C2 | Past-paper MCQ topic groups, filtered question counts and original question references | done | 33 |
| C3 | Subject-specific lecture MCQ topics and selectable past-paper years | done | 34 |
| D5 | Focused original MCQ view with printed question numbers and numbered answers | done | 35 |
| D6 | Legible printed question number and direct navigation to the original highlighted PDF question | done | 36 |
| E4 | Immediate marking-key review and hardware-aware shared textbook reranking | done | 37 |
| B2 | Singlish and mixed-script questions in Study Desk and Tutor mode | done | 38 |
| B3 | Verified textbook search for abbreviated Singlish paraphrases | done | 39 |
| D7 | Sequential practice navigation, full Part II answer booklet, map drawing and handwritten scheme review | done | 40 |
| D8 | Reliable Gemini review, Singlish answers and paper-style numbering | done | 41 |

### Complete application redesign

This sequence supersedes the pending navigation plan. Commits 42 and 43 provide the catalogue, session resume and validated subject routes.

| Step | Feature | Status | Commit |
| --- | --- | --- | --- |
| 1 | Contextual navigation, account controls and shared styles | done | 44 |
| 2 | Illustrated sign-in and registration | done | 45 |
| 3 | Illustrated subjects-only landing page | done | 46 |
| 4 | Five illustrated subject activities | done | 47 |
| 5 | Conversational Study Desk and references | done | 48 |
| 6 | Paper type, year, confirmation and resume | done | 49 |
| 7 | Original paper MCQ workspace | done | 50 |
| 8 | Essay booklet and full paper | done | 51 |
| 9 | Grade and textbook topic selection | done | 52 |
| 10 | Topic sources and past-paper years | done | 53 |
| 11 | Validated textbook-grounded model MCQs | done | 54 |
| 12 | Exam results and answer review | done | 55 |
| 13 | Subject analytics and paper comparisons | done | 56 |
| 14 | Document library and administration | done | 57 |
| 15 | Responsive polish and end-to-end verification | done | 58 |

### Learn Lessons and My Study Plan

| Step | Feature | Status | Commit |
| --- | --- | --- | --- |
| 1 | Workflow design and Science pilot coverage | done | 62 |
| 2 | Textbook-linked lesson catalogue and published API | done | 63 |
| 3 | Subject lesson browsing and bilingual reader | done | 64 |
| 4 | Key theory and saved short notes | done | 65 |
| 5 | Lesson MCQ and written quick checks | done | 66 |
| 6 | Lesson completion, practice outcomes, and mistakes | done | 67 |
| 7 | Exam date and owned study preferences | done | 68 |
| 8 | Reproducible daily scheduling and rebalancing | done | 69 |
| 9 | Today, This Week, and Exam Countdown | done | 70 |
| 10 | Daily revision driven by submitted mistakes | done | 71 |
| 11 | Weekly mixed review and priority updates | done | 72 |
| 12 | Admin publication and reviewed Science pilot | done | 73 |
| 13 | Full lesson and revision journey verification | done | 74 |
| 14 | Study plan saves and four locally published Science lessons | done | 75 |

### Assessment and revision expansion

| Step | Feature | Status |
| --- | --- | --- |
| 1 | Booklet rubric matching and recovery storage | done |
| 2 | Booklet scan correction and printable comparison | done |
| 3 | Unseen questions targeting the skill to revise | planned |
| 4 | Mathematics method and Science diagram scoring | planned |
| 5 | 3D History map rendering and pin placement | planned |
| 6 | Subject drill routes and scoring feedback | planned |
| 7 | Offline revision pack data and synchronization | done in the subscription rollout |
| 8 | Offline study interface | done in the subscription rollout |
| 9 | Grade 10 and 11 term work and ICT | planned |
| 10 | Term practice catalogue and student navigation | planned |
| 11 | End-to-end verification | planned |

### Student subscriptions and tuition workspace

The [17-commit rollout](docs/subscriptions-and-tuition.md) incorporates the pending unseen-question, skill-drill, and offline revision work. Grade 10 and 11 term work and ICT remain in the assessment and revision registry.

| Step | Feature | Status |
| --- | --- | --- |
| 1 | Teacher role, provisioning, and portal-specific authentication | done |
| 2 | Illustrated teacher and operator sign-in | done |
| 3 | Separate teacher and platform workspaces | done |
| 4 | Class ownership, enrolment and join codes | done |
| 5 | Class assignments linked to owned timed exam attempts | done |
| 6 | Teacher-owned aggregate class results | done |
| 7 | Homework based on class marking feedback | done |
| 8 | Free and Plus entitlements and successful grading credits | done |
| 9 | Configurable PayHere checkout, verified notifications, and cancellation | done |
| 10 | Bilingual student subscription and receipts | done |
| 11 | Thirty- and sixty-day Exam Sprint | done |
| 12 | Timed weekly mock and unseen follow-up by skill | done |
| 13 | Maths methods, Science diagrams, and 3D History map marking | done |
| 14 | Weekly progress and student-controlled report export | done |
| 15 | Reviewed offline packs and owner-scoped result sync | done |
| 16 | Offline reader, downloadable lessons, and reconnect sync | done |
| 17 | Release verification | planned |

## Decisions

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-12-18 | Persist stable lesson IDs and resolve present-day chapter IDs against reviewed textbook references. | The current chapter response ID can change when textbook chunks are rebuilt. |
| 2026-12-18 | Allocate plan work by local calendar day and retain completed tasks during rescheduling. | Students need dates that match their study week and a preserved record of finished work. |
| 2026-11-28 | Treat `*_paper.pdf` as a candidate paper, `*_answer.pdf` as a candidate marking scheme, and `Text Book/` as candidate textbooks | Both subjects follow these path patterns. Inventory will verify the classification. |
| 2026-11-28 | Run the API and web on the host with Compose for PostgreSQL and Redis | Keeps the foundation focused on local development. Container application images are scheduled for step 20. |
| 2026-11-28 | Bind PostgreSQL and Redis to loopback with defaults 55432 and 56379 | Keeps the development services local and avoids common default-port conflicts. |
| 2026-11-28 | Bundle Noto Sans Sinhala through Fontsource | Lets builds and browser rendering use local assets after installing dependencies. |
| 2026-11-28 | Disable Next.js agent file generation | Keeps this repository's root brief authoritative for web work. |
| 2026-11-28 | Use repository-relative document paths as record keys and index SHA-256 by subject | Keeps separate records for paths that may reuse the same bytes. |
| 2026-11-28 | Store 1,024-dimensional embeddings with a cosine HNSW index and generated `simple` tsvectors with a GIN index | Matches BGE-M3 and supports hybrid search when retrieval is added. |
| 2026-11-28 | Run PostgreSQL integration tests on disposable databases when explicitly selected | Verifies production DDL and UTF-8 storage while the default CI suite uses offline migration SQL and synthetic fixtures. |
| 2026-11-28 | Sample at most the first three PDF pages and the middle page. Prefer explicit filename and folder labels, with sampled headings as fallback evidence. | Confirms available metadata before full extraction. Scanned or ambiguous samples can leave language, year, or paper numbers unconfirmed. |
| 2026-11-28 | Keep each relative path in the manifest and document registry and report repeated checksums as linked filenames | Preserves all source paths while surfacing the need to verify conflicting year labels. Stable path and hash pairs keep their current database state. |
| 2026-11-28 | Use 220 dpi grayscale with Tesseract `sin+eng` when embedded text is sparse, garbled, or uses legacy font encodings | Gets readable text from local scanned and legacy-font pages with a fixed, reproducible OCR profile. |
| 2026-11-28 | Retry first-pass OCR below 0.45 with adaptive Otsu thresholding and keep the higher score | The weak Science 2025 marking scheme benefited from adaptive thresholding in a four-page diagnostic. |
| 2026-11-28 | Checkpoint each page in PostgreSQL against the source checksum and extraction profile | Allows a rerun to retry missing pages while keeping completed work. |
| 2026-11-28 | Keep chunks within a PDF page, using recognized headings and 300–500-token windows for longer text with about 60 tokens of overlap | Keeps citations precise and preserves Sinhala conjuncts. Short pages and heading boundaries can produce shorter chunks. |
| 2026-11-28 | Require at least three consistent OCR page-number observations, including a nearby match | Avoids treating isolated exercise numbers as printed page labels. |
| 2026-11-28 | Pin the BGE-M3 revision and resume embeddings by passage text and model profile | Keeps vectors reproducible and avoids recomputing completed batches. |
| 2026-11-29 | Default to the first four PDF pages for Part I, 40 four-option questions, one mark each, and 60 minutes | Matches the local O/L paper layout. Local corrections can set the page range, question count, option count, and duration. |
| 2026-11-29 | Pair by subject and year, withhold ambiguous key entries, and use private verified transcriptions for scanned answer grids | Avoids mistaking the copied exam pages for a marking key or guessing the accepted answer. |
| 2026-11-29 | Compare the stored extraction against a private 260 dpi Tesseract `sin+eng` layout pass on the 24 MCQ pages | Question ranges were checked against the paper images. Local page transcripts use complete labeled blocks, and conflicting stems are held. |
| 2026-11-29 | Use the printed three-hour Part II duration, verified PDF section pages, and separately scored rubric points | The local scans mix whole-question and per-part scores. Transcribed independent points can be applied in private corrections. |
| 2026-11-29 | Build topics from current textbook chapter identifiers seen on at least two pages of the same book | Section headings and chapter text support subject-scoped matching. Uncertain OCR and matches can be left unassigned. |
| 2026-11-29 | Fuse up to 30 vector and keyword candidates, rerank to five, and require a matching passage quote before releasing an answer | Preserves page provenance and allows an insufficient-evidence refusal. The default score threshold of 0.45 awaits calibration. |
| 2026-11-29 | Use GCP for the planned Step 20 deployment workflow | Cloud target selected by the user. |
| 2026-11-29 | Keep access tokens in browser memory and store only refresh-token digests in PostgreSQL | A same-origin HttpOnly cookie restores sessions. Only authenticated requests can access private textbook PDFs. |
| 2026-11-29 | Enforce deadline grace on the server and persist lock-mode transitions under the session row lock | Reconnecting clients recover the correct position. Retries and the expiry worker share one submission path. |
| 2026-11-29 | Render countdowns from API timestamps plus a monotonic browser clock | Browser display remains accurate across rerenders and refresh. Local storage keeps the session ID and view selection. |
| 2026-11-29 | Award rubric credit only for a copied substring and use the reviewed rubric to build model answers | Prevents fabricated evidence and bounds marks. Locator results require retrieval relevance and can be absent. |
| 2026-11-29 | Generate questions in the source passage's language and require the answer and distinct rubric excerpts to appear there | Stores verifiable provenance and prevents saving unsupported drafts. |
| 2026-11-29 | Keep four recent answered turns and a bounded redacted summary in Redis for one hour | Supports follow-ups without retaining unbounded conversation history. |
| 2026-11-29 | Limit the tutor to four tool calls and bind account and submitted-session IDs at the API | Tool results use the same permissions as direct service calls. |
| 2026-12-15 | Keep a single timed Part II booklet and use the matching PDF scheme for optional Gemini review. | Parsed rubrics cover only some questions. Allow students to choose questions and inspect the original scheme after submission. |
| 2026-12-15 | Label each Gemini image with its role and source page. | Printed page numbers and attachment positions can differ from PDF pages. |
| 2026-12-15 | Prefer the open session saved on this device, then the latest resumable session for the account. | Students can resume after switching browsers. The exam engine enforces per-question expiry. |
| 2026-12-15 | Resolve the requested path in place after authentication and allow only known views and catalogue subjects. | Browser history and direct links retain context without accepting a redirect URL. |
| 2026-12-15 | Use one contextual back action and put account actions in a keyboard-accessible disclosure. | Keeps the page width available for studying, including on phones. |
| 2026-12-15 | redesign login and registration experience | Login and registration share an illustrated bilingual form with password checks and internal return paths. |
| 2026-12-15 | build illustrated subjects-only landing page | Subject cards use a local watercolor atlas and a fallback sketch. Resume is offered inside matching Paper Practice. |
| 2026-12-15 | create five-card subject experience | Five illustrated activities share one choice component and retain the subject path. |
| 2026-12-15 | redesign conversational study desk | Study Desk uses scoped chat IDs and a responsive reference pane. Markdown rendering excludes embedded links and images. |
| 2026-12-15 | replace timed setup with paper type and year selection | Paper Practice derives selectable years, question totals and combined durations from matching paper documents. The server controls timing. |
| 2026-12-15 | redesign original paper MCQ workspace | Exams use a compact timer strip, four-option original paper view, zoom controls and unanswered count before submission. |

| 2026-12-16 | redesign essay booklet and full paper experience | The booklet keeps optional numbered answers, counts words, previews scanned pages before insertion and supports zoomable map drawing with shapes and erasing. |

| 2026-12-16 | implement grade and textbook topic selection | The grade picker resolves textbook contents by subject and current document checksum. Chapter names and sections come from indexed textbooks. |

| 2026-12-16 | implement topic source and past-paper year selection | Chapter counts and sessions share one question selection function that deduplicates source checksums and excludes uncertain text matches. |

| 2026-12-16 | generate validated textbook-grounded model MCQs | Model MCQs use the server gateway, literal excerpt checks and an independent validation pass. Only accepted item IDs enter practice. |

| 2026-12-16 | redesign exam results and intelligent answer review | Submitted results provide answer positions, elapsed time, score filters, separate booklet estimates and independent retries. |

| 2026-12-16 | implement subject analytics and paper comparisons | Subject reports page through saved attempts, isolate provisional and AI scores and compare matching questions and denominators. |

| 2026-12-16 | redesign document library and administration | The illustrated library uses session-authorized schemes, language and year filters, fullscreen and page jump. Admin separates grade-aware uploads and processing. |

| 2026-12-16 | complete responsive polish and verify all student journeys | Student routes require subject context, resume filters by subject, and PDF text search scans pages on demand. Synthetic fixtures exercise both languages and generated MCQ submission. |

## Known issues and limits

- The API health route exposes process liveness. Use Alembic and the database integration suite to check schema readiness.
- npm reports ESLint 9 as unsupported. The Next.js lint config's React, import, and accessibility plugins currently declare ESLint 9 peer compatibility.
- Extraction quality scores summarize supported text and OCR confidence. Character accuracy and Sinhala speech recognition/synthesis quality await evaluation with labelled inputs.
- Textbook chapter, section, and printed page labels depend on OCR evidence. Printed labels were corroborated on 221 pages, including 214 in History and 7 in Science. Every chunk has an exact PDF page reference.
- The inventory sample leaves the paper number unconfirmed for all 18 papers and schemes and the document language unconfirmed for 17 files. The extraction records include page-level language. The Science 2022 and 2023 duplicate year labels require review before treating those sources as separate papers or schemes.
- MCQ parsing status measures structural coverage. OCR accuracy and retention of shared diagrams and tables require review against the source PDFs. [History MCQ review](docs/parse-review-mcq-history.md) · [Science MCQ review](docs/parse-review-mcq-science.md)
- Essay scans contain tables and alternative-answer allocations that require source review. Topic confidence is a classification heuristic. [History essay review](docs/parse-review-essay-history.md) · [Science essay review](docs/parse-review-essay-science.md)
- The Q&A smoke fixture checks citation behavior with fake models. Cross-language retrieval accuracy, answer faithfulness, and latency on real textbooks await measured evaluation.
- One local English Science question produced a quote-checked citation in 103 seconds with the CPU reranker. A latency distribution and Sinhala quality measurements await the evaluation harness.
- Topic exercises still require stored rubrics for individual essay parts. Full Part II booklets use the original pages. AI marks are estimates and Sinhala handwriting accuracy and human agreement await labelled samples.
- Project quality, latency, and grading metrics await the corresponding evaluation scripts and real runs.
- Real-model Ragas and human grading agreement, labelled Sinhala and English speech measurements, LoRA training, and the live GCP run remain pending.
- The 45-second local synthetic load runs recorded no request failures at 50 and 100 users. Aggregate p95 was 150 ms and 1,500 ms respectively. [Load test results](docs/load-test.md)
- The original commit retains raw PDFs. See the [data policy](docs/data-policy.md) before making the repository public.

## Change log

| Commit | Message | Date | Summary |
| --- | --- | --- | --- |
| 1 | chore: scaffold monorepo, AGENTS.md, repo policy, Docker Compose, CI skeleton | 2026-11-28 | Added the health API, bilingual web scaffold, local data services, and offline checks. Removed 22 PDFs from tracking and documented the data policy. |
| 2 | feat(db): schema, models, migrations | 2026-11-28 | Added 14 PostgreSQL models, revision 0001, bilingual subjects, vector and full-text indexes, migration tests, and the schema ERD. |
| 3 | feat(ingest): data inventory and manifest | 2026-11-28 | Classified and registered 22 local PDFs. Added the metadata manifest, review report, and synthetic fixture tests. Confirmed a rerun made zero database updates. |
| 4 | feat(ingest): text extraction and OCR fallback | 2026-11-28 | Added resumable page extraction, bilingual OCR, migration 0002, private exports, synthetic tests, and the quality review report. |
| 5 | feat(index): textbook chunking and embeddings | 2026-11-28 | Added page-aware textbook chunks, migration 0003, resumable BGE-M3 indexing, and page-reference spot checks. |
| 6 | feat(parse): MCQ parser and answer keys | 2026-11-29 | Added migration 0004, regex and optional structured parsing, scheme keys, local corrections, and both MCQ review reports. |
| 7 | feat(parse): essay parser, rubric points, topic tagging | 2026-11-29 | Added marked part and rubric parsing, chapter-based topic tagging and migration 0005, local corrections, and both essay review reports. |
| 8 | feat(rag): hybrid retrieval, reranker, cited Q&A | 2026-11-29 | Added hybrid search, a local reranker, verified citation streaming, and five Sinhala plus five English smoke cases. |
| 9 | feat(auth): JWT auth, roles, usage limits, web shell | 2026-11-29 | Added accounts, refresh rotation, daily quota, and a responsive bilingual study workspace with textbook citation viewing. |
| 10 | feat(exam): timed session engine and MCQ grading | 2026-11-29 | Added server-owned timer modes, Redis expiry jobs, session saves and navigation, and quiz results with time and topic scores. |
| 11 | feat(web): paper setup, MCQ quiz, essay writing, results UI | 2026-11-29 | Added responsive timed practice, a question palette, periodic essay saves, resume, results, and two Playwright smoke cases. |
| 12 | feat(grading): essay grader, textbook locator, handwritten answers | 2026-11-29 | Added evidence-checked rubric grading, saved feedback, cited missed points, and editable handwriting transcription. |
| 13 | feat(practice): topic and past-paper modes, model question generator | 2026-11-29 | Added practice filters, mixed paper selection, source-verified question generation, and migration 0008. |
| 14 | feat(safety): guardrails, multi-turn memory, progress | 2026-11-29 | Added bilingual safety fixtures, authenticated conversation rewriting, and a cumulative topic subject progress report. |
| 15 | feat(agent): LangGraph tutor agent | 2026-11-29 | Added streaming tutor routing, scoped tools, weak-topic practice, and scripted graph tests. |
| 16 | feat(evals): eval harness and CI regression gate | 2026-11-29 | Added language-split synthetic scores, an offline baseline gate, and manual Ragas and human grading comparisons. |
| 17 | feat(observability): tracing, cost logs, LLM gateway | 2026-11-29 | Added spans, stage latency reports, model usage persistence, and Redis throttling and scope caching. |
| 18 | feat(voice): real-time voice tutor | 2026-11-29 | Added microphone WebSocket, streaming structured generation, speech boundaries and interruption, browser TTS, and a local WER command. |
| 19 | feat(finetune): LoRA experiment | 2026-11-29 | Added a private dataset export, PEFT and TRL training script, and MLflow held-out comparison. Training remains pending. |
| 20 | feat(ops): deployment, load test, public-ready demo, final docs | 2026-11-29 | Added the original-data demo, container builds, GCP workflow, two measured local load runs and recruiter README. Locked the essay editor during navigation saves. |
| 21 | feat(web): redesign the full-screen bilingual workspace | 2026-11-29 | Redesigned entry, navigation and study surfaces, and brought textbook citations into a keyboard-accessible viewer. |
| 22 | feat(study): add subject chat and a PDF library | 2026-11-29 | Added a streamed chat transcript and composer filters, preserved recent turn citations, and opened registered textbooks and past papers in the paged viewer. |
| 23 | fix(exam): show the selected paper year | 2026-11-30 | Included paper identity in restored exam sessions and displayed the year above the timer. |
| 24 | fix(ingest): restore full reviewed MCQ papers | 2026-11-30 | Recovered 240 keyed questions with original-paper rendering and supported alternate marks in revision 0010. |
| 25 | feat(ingest): add optional Gemini MCQ transcription | 2026-11-30 | Added Gemini structured OCR extraction with an explicit CLI switch and independent verified marking keys. |
| 26 | feat(admin): register subjects and import private PDFs | 2026-11-30 | Added authenticated subject creation, local PDF registration, and OCR, indexing and paper matching through the worker. |
| 27 | feat(web): add the subject and document admin panel | 2026-11-30 | Added administrator navigation, bilingual subject and PDF forms, Gemini opt-in, and import status. |
| 28 | feat(web): move workspace controls into a collapsible sidebar | 2026-11-30 | Removed the global header, persisted desktop sidebar visibility and added a compact mobile menu. |
| 29 | fix(web): fit PDF pages to the available viewer | 2026-11-30 | Fit PDF pages to both dimensions on resize and added a fit-width reading mode. |
| 30 | feat(exam): place the original MCQ paper beside the answer panel | 2026-11-30 | Synced the source page to each question, stacked the panels on phones and bundled the local PDF.js scan decoders. |
| 31 | feat(study): add Gemini selection and textbook-linked practice review | 2026-11-30 | Added configurable Gemini study and generated essay models, draft validation, missed MCQ review and the split essay workspace. |
| 32 | feat(exam): show textbook topics and sections for missed MCQs | 2026-12-14 | Used Gemini to match missed questions to quoted textbook passages, including a scanned page fallback, and displayed the indexed chapter and section. |
| 33 | feat(practice): group original past-paper MCQs by topic | 2026-12-14 | Applied Gemini-assisted topic tags to all 240 keyed History and Science questions in six practice papers. Filtered topic counts by year and origin and displayed the original question reference during practice. |
| 34 | feat(practice): select past-paper years for lecture MCQs | 2026-12-14 | Added subject-specific lecture topic and year selection. Sessions include all keyed original MCQs from checked years without a manual origin or question count. |
| 35 | feat(practice): focus past-paper MCQs on the original question | 2026-12-14 | Added PDF crop regions from the private local index, a full-page toggle, and numbered answer choices for sourced MCQs. |
| 36 | fix(practice): clarify original MCQ questions and answer selection | 2026-12-14 | Made the printed question number more prominent, used stored choice positions, and added a reading link that outlines the original PDF question. Corrected the private transcription of the History 2023 question 7 table and choices against the scan. |
| 37 | perf(study): accelerate textbook retrieval and answer review | 2026-12-14 | Selected the GPU for shared reranking when available, kept CPU fallback, and showed the marking key and original paper before the textbook lookup completes. |
| 38 | feat(study): understand Singlish and mixed-script questions | 2026-12-14 | Converted recognized Singlish during the scope check, inferred the typed reply language, and preserved textbook citation and subject filtering behavior. |
| 39 | fix(study): match abbreviated Singlish paraphrases | 2026-12-15 | Normalized shorthand questions about a role and retried one alternate textbook phrasing when the first Singlish answer could not be verified. |
| 40 | feat(exam): complete Part II booklets and scheme review | 2026-12-15 | Added sequential MCQ navigation, top results action, full-paper writing and map tools, multi-page scans, and optional Gemini feedback with scheme page links. Revision 0011 stores booklets separately. |
| 41 | fix(exam): verify Singlish booklet reviews and scheme references | 2026-12-15 | Added paper-style markers, Singlish grading instructions, labelled scheme pages and one retry for invalid reviews. |
| 42 | feat(web): add the subject-first home screen | 2026-12-15 | Added localized illustrated subject cards, a filtered Library entry, session resume and browser coverage for catalogue states. |
| 43 | feat(web): define subject-first routes and navigation | 2026-12-15 | Added subject and activity addresses, guarded access, browser navigation and sign-in return tests. |
| 44 | refactor(web): replace dashboard shell with contextual navigation | 2026-12-15 | Removed the sidebar, introduced the bilingual header and account disclosure, and updated the navigation and exam browser tests. |
| 45 | feat(auth): redesign login and registration experience | 2026-12-15 | Login and registration share an illustrated bilingual form with password checks and internal return paths. |
| 46 | feat(web): build illustrated subjects-only landing page | 2026-12-15 | Subject cards use a local watercolor atlas and a fallback sketch. Resume is offered inside matching Paper Practice. |
| 47 | feat(web): create five-card subject experience | 2026-12-15 | Five illustrated activities share one choice component and retain the subject path. |
| 48 | feat(study): redesign conversational study desk | 2026-12-15 | Study Desk uses scoped chat IDs and a responsive reference pane. Markdown rendering excludes embedded links and images. |
| 49 | feat(practice): replace timed setup with paper type and year selection | 2026-12-15 | Paper Practice derives selectable years, question totals and combined durations from matching paper documents. The server controls timing. |
| 50 | feat(exam): redesign original paper MCQ workspace | 2026-12-15 | Exams use a compact timer strip, four-option original paper view, zoom controls and unanswered count before submission. |
| 51 | feat(exam): redesign essay booklet and full paper experience | 2026-12-16 | The booklet keeps optional numbered answers, counts words, previews scanned pages before insertion and supports zoomable map drawing with shapes and erasing. |
| 52 | feat(mcq): implement grade and textbook topic selection | 2026-12-16 | The grade picker resolves textbook contents by subject and current document checksum. Chapter names and sections come from indexed textbooks. |
| 53 | feat(mcq): implement topic source and past-paper year selection | 2026-12-16 | Chapter counts and sessions share one question selection function that deduplicates source checksums and excludes uncertain text matches. |
| 54 | feat(ai): generate validated textbook-grounded model MCQs | 2026-12-16 | Model MCQs use the server gateway, literal excerpt checks and an independent validation pass. Only accepted item IDs enter practice. |
| 55 | feat(results): redesign exam results and intelligent answer review | 2026-12-16 | Submitted results provide answer positions, elapsed time, score filters, separate booklet estimates and independent retries. |
| 56 | feat(progress): implement subject analytics and paper comparisons | 2026-12-16 | Subject reports page through saved attempts, isolate provisional and AI scores and compare matching questions and denominators. |
| 57 | feat(library): redesign document library and administration | 2026-12-16 | The illustrated library uses session-authorized schemes, language and year filters, fullscreen and page jump. Admin separates grade-aware uploads and processing. |
| 58 | test(app): complete responsive polish and verify all student journeys | 2026-12-16 | Student routes require subject context, resume filters by subject, and PDF text search scans pages on demand. Synthetic fixtures exercise both languages and generated MCQ submission. |
| 59 | feat(exam): display the 2025 Science Word transcription | 2026-12-16 | Render the current Science Part I question in the question pane with its original choices and figures. |
| 60 | fix(exam): verify Science figures and reopen original questions | 2026-12-16 | Replace inaccurate figure extracts with checked PDF crops and let students inspect the original question during practice. |
| 61 | feat(exam): add numbered Science Part II answer spaces | 2026-12-16 | Show the Word essay questions and their nested answer labels alongside the saved booklet. |
| 62 | docs(learning): define lesson and study plan workflows | 2026-12-18 | Map reusable services, audit local Science question coverage, and specify the 13-step lesson and revision delivery sequence. |
| 63 | feat(lessons): add the textbook-linked lesson catalogue | 2026-12-18 | Add a published lesson API backed by current textbook chapters and verified source identity. |
| 64 | feat(web): add lesson browsing and the lesson reader | 2026-12-18 | Add responsive grade and chapter browsing, an authenticated source viewer, and textbook-scoped chat. |
| 65 | feat(lessons): add key theory and saved short notes | 2026-12-18 | Store reviewed note variants and account-scoped bookmarks with direct links. |
| 66 | feat(practice): add lesson MCQs and written quick checks | 2026-12-18 | Reuse server-controlled sessions for reviewed practice and expose keys and rubric points after submission. |
| 67 | feat(progress): track lesson completion and practice results | 2026-12-18 | Track optional reading completion separately from saved quick-check scores and retry history. |
| 68 | feat(planner): add study preferences and exam dates | 2026-12-18 | Add account-owned study preferences and an exam calendar with available study time. |
| 69 | feat(planner): generate and rebalance daily study tasks | 2026-12-18 | Schedule deterministic lesson and timed-practice tasks within daily capacity, retaining completed work. |
| 70 | feat(web): add the today view and exam countdown | 2026-12-18 | Add bilingual schedule views, countdown, task links, completion and rescheduling. |
| 71 | feat(revision): schedule daily reviews from mistakes | 2026-12-18 | Schedule keyed mistakes and skipped answers with account-scoped retakes and configurable spacing. |
| 72 | feat(revision): add weekly mixed review and plan updates | 2026-12-18 | Mix reviewed questions from studied lessons and feed revision results into the next schedule. |
| 73 | feat(admin): add reviewed lesson publishing and the science pilot | 2026-12-18 | Add draft review, version-checked textbook pages and figures, and free-sample controls. Document the Science review gap. |
| 74 | test(learning): verify the complete lesson and revision journey | 2026-12-19 | Verify editorial and student access, lesson practice, spaced revision, rescheduling, mobile notes and source views. |
| 75 | fix(learning): save study plans and publish the Science starters | 2026-12-19 | Send JSON for learning writes, show actionable save errors, and publish source-checked local lessons across two grades. |

### Curriculum expansion

- Step 76. Six checksum-matched books support 99 chapter guides with original revision aids and checks. Install with `.\.venv\Scripts\python.exe -m app.ingest.publish_guides --apply`. See docs/learning-workflows.md for limits and checks. Planner pairs reading with checks and links weekly mistakes to notes.

## Studio redesign sequence

Planned steps 01–24 cover navigation, extraction, lessons, study tools, practice and verification.

- Studio 01 · docs: define interactive learning architecture and redesign requirements

- Studio 02 · feat(ui): introduce modern illustrated educational design system

- Studio 03 · refactor(navigation): replace global header with contextual page controls

- Studio 04 · feat(ui): add reusable educational sketches and motion components

- Studio 05 · feat(ui): redesign authentication subjects and activity selection

- Studio 06 · feat(learning): add versioned lesson sections and interactive content models

- Studio 07 · feat(ingest): extract structured textbook content figures tables and formulas

- Studio 08 · feat(ai): generate and verify source-grounded educational lessons

- Studio 09 · feat(curriculum): process grade ten and eleven lessons across all subjects

- Studio 10 · feat(learning): build illustrated grade and chapter browsing experience

- Studio 11 · feat(learning): replace textbook page reader with interactive lesson content

- Studio 12 · feat(learning): implement interactive science history and buddhism visualizations

- Studio 13 · feat(studio): introduce responsive lesson studio and material generation services

- Studio 14 · feat(studio): add multilingual audio lessons and playback controls

- Studio 15 · feat(studio): generate illustrated educational slide presentations

- Studio 16 · feat(studio): add adaptive flashcards and spaced repetition

- Studio 17 · feat(quiz): generate and validate minimum ten mcqs per published lesson

- Studio 18 · feat(quiz): build interactive lesson quizzes feedback and mistake revision

- Studio 19 · feat(studio): add multilingual revision notes annotations and pdf export

- Studio 20 · feat(studio): implement interactive knowledge maps and concept exploration

- Studio 21 · feat(tutor): connect contextual study assistance and practice workflows

- Studio 22 · feat(insights): redesign learning analytics and illustrated resource library

- Studio 23 · feat(planner): deliver adaptive study calendar daily revision and exam countdown

### Core O/L subjects

- Mathematics, Sinhala Language and Literature, and English Language join History, Science and Buddhism through the local catalogue importer.
- The reviewed local source set covers 2021–2025 and Grade 10–11. Library PDF availability is separate from OCR and marking readiness. See [core subject sources](docs/ol-core-subjects.md).
- Core subject follow-up 1 of 5. Import all 40 answers from reviewed paper and marking-scheme pairs with checksum checks and original PDF page mapping.
- Core subject follow-up 2 of 5. Add reviewed PDF layouts and timed written booklets, including standalone full papers for Mathematics and English.
- Core subject follow-up 3 of 5. Publish source-linked chapter readers, retain chapter mappings during indexing, and route students to available topic practice.
- Core subject follow-up 4 of 5. Fit the six subject choices in two rows on desktop and three compact rows on phones.

### Textbook notes reader

| Step | Status | Change |
| --- | --- | --- |
| 1 | Done | `style(web): unify the subject catalogue background` removes the dots and color washes so the header and catalogue share the workspace paper color. The illustrated subject cards and corner sketches stay available. |
| 2 | Done | `docs(learning): audit local textbook reader coverage` records the 12 editions and adds a read-only source, OCR, and layout audit. See [textbook notes](docs/textbook-notes.md). |
| 3 | Done | `feat(learning): extract structured textbook text` retains native text geometry and uses the indexed OCR for legacy fonts and scans. Headings, paragraphs and list entries preserve Unicode and source wording. |
| 4 | Done | `feat(learning): extract original textbook figures and tables` finds separate image and drawing regions, preserves ruled tables, and measures asset candidates per edition. |
| 5 | Done | `feat(learning): serve source-linked textbook notes` adds an idempotent local chapter builder and authenticated original-asset routes. The existing lesson IDs, progress and notes are reused. |
| 6 | Done | `feat(web): add the continuous textbook notes reader` introduces a linked outline, selectable chapter text, original artwork, and a compact outline on narrow screens. |
| 7 | Done | `feat(web): connect textbook notes to lesson navigation and tools` adds grade-aware chapter switching, remembers a chapter page, and connects the new reader to Study Desk and Studio links. |
| 8 | Done | `test(learning): verify textbook notes across the six subjects` checks complete chapter ranges, original assets, mobile navigation, and the six local subject catalogues. The reader flags transcribed pages and distinguishes section headings from decimal measurements. |

### Studio and study dashboard redesign

See [Studio and dashboard workflows](docs/studio-redesign.md) for material selection, textbook source links, and verification commands.

1. Identify OCR artifacts and validate the language of study material.
2. Apply text cleanup to the lesson reader, with original pages as references.
3. Build shared, source-linked concepts for all Studio views.
4. Add original Sinhala study material for the reported chapters.
5. Create the Studio workspace and accessible tool navigation.
6. Redesign Audio Overview around language-matched narration and transcripts.
7. Redesign Slide Deck and source-page navigation.
8. Redesign Flashcards and spaced recall.
9. Redesign Quiz with answer explanations and self-checks.
10. Redesign Short Note and personal annotations.
11. Redesign Mind Map and concept navigation.
12. Redesign My Study Plan.
13. Redesign Progress and its charts.
14. Verify the redesign and document coverage.

### Lesson fidelity and concept review

1. Serve the original lesson pages intact and restore verified missing graphics.
2. Name inspected sections from the textbook and write focused study questions for the reported lessons.
3. Build a responsive reader with original pages, selectable text, and a new Studio entry.
4. Build recall cards and map branches around source concepts.
5. Verify mobile reading, original artwork, and Studio interactions.

The reader opens scanned chapters in Original layout. Selectable text keeps the section links,
and each original page can open in the existing textbook viewer for magnification.
Studio keeps source pages as references. Flashcards cover named concepts, and maps group
those concepts under the chapter's headings or reviewed themes.
The [Studio workflow guide](docs/studio-redesign.md) describes the source-checked Sinhala
repairs and the browser and API verification commands.

### Study workspace alignment and PDF scrolling

1. Align Learn Lessons, the chapter reader, Library, Progress, and My Study Plan to the same workspace gutters.
2. Adapt the reading columns, chapter and Library cards, and dashboard panels to their available width.
3. Support continuous scrolling in the textbook and paper dialog.
4. Verify aligned desktop and mobile layouts and PDF navigation.

Study workspace panels share the same outer edges. The reading column expands with the
display while selectable text keeps a comfortable line length and the side rails stack on phones.
The full PDF dialog scrolls through nearby rendered pages and keeps its toolbar in view.
The browser suite checks shared gutters at 1920 px and 360 px and exercises mouse-wheel scrolling,
page jumps, text search, and portrait and landscape PDF fitting.

### Mark Recovery and O/L Readiness Check

1. Grade saved rewrites against the original written-answer rubric and keep the exam result intact.
2. Add the Mark Recovery comparison to written results.
3. Score short, original readiness checks and prioritize suitable chapters in the study planner.
4. Add the student readiness flow and verify both features.

Mark Recovery opens beneath the original marking points for a written answer. It saves
the latest successful rewrite as practice and compares it point by point.
The readiness check scores six original questions per core subject on the server and
uses missed chapter results to prioritize the first reading task in the study planner.
See the [learning workflow guide](docs/learning-workflows.md) for both entry points and
their offline test commands.
