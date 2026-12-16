# Examiner AI

Examiner AI is a Sinhala and English exam-prep workspace. Students can ask a
textbook question, open a cited PDF page, practise timed papers, and review
marks and missed rubric points. Both language interfaces use the same server
deadlines and attempt history.

- **Study desk** streams citation-checked answers. The private-corpus setup
  combines BGE-M3 vectors, PostgreSQL keyword search and a reranker.
- **Paper Practice** opens MCQ, essay and full papers by year. Server deadlines
  continue while away. Return to that subject's Paper Practice to resume.
- **MCQ Practice** starts with Grade 10 or 11. Choose an indexed chapter, then
  select past-paper years or request a Gemini set. Only matches with sufficient
  evidence are included. A missing chapter means the book needs indexing or
  heading review. Gemini requires a server-side key and may return fewer items
  than requested.
- **Progress** shows saved attempts for one subject. Load earlier attempts to
  extend the report. Only papers with matching question IDs and mark totals
  can be compared. Open an attempt to review or retry a missed MCQ.
- **Library** lists textbooks and papers. A matching submitted answer booklet
  unlocks its marking scheme when there is no active attempt for that paper.
  Text search requires an embedded text layer.
- **Results** show keyed MCQ marks and evidence-checked essay rubric marks.
  Missed points can link back to the textbook when there is a match.
- **Tutor and voice** include a LangGraph tutor, optional microphone
  transcription, interruption and browser speech synthesis.

## Run with your local textbooks and past papers

Use the private local setup for the real retrieval, marking schemes and Ollama
workflows. Start PostgreSQL, Redis, Ollama, the API, the expiry worker and the web
app. After signing in, choose a subject and one of its five activities.
Administrators can open **Admin** from the account menu to register subjects,
upload materials and follow processing jobs. Accounts created on the
private database have their own practice history.
[Private setup and import commands](docs/local-development.md#local-setup)

## Run the demo

The Docker demo uses an original two-page school-garden textbook, one bilingual
MCQ paper, one bilingual essay paper and marking keys. It uses deterministic
study and rubric responses so it runs without model weights or provider keys.
Real textbooks and past papers are excluded from the demo and its container images.
[Original fixtures](sample_data/water.json) · [Data policy](docs/data-policy.md)

With Docker Compose running, enter these commands in PowerShell from the root.
They create a local demo credential file on first run and start an isolated
PostgreSQL, Redis, API, worker and web stack.

```powershell
if (-not (Test-Path .env.demo)) {
    @(
        "DEMO_POSTGRES_PASSWORD=$([guid]::NewGuid().ToString('N'))"
        "DEMO_AUTH_JWT_SECRET=$([guid]::NewGuid().ToString('N'))$([guid]::NewGuid().ToString('N'))"
    ) | Set-Content -Encoding utf8 .env.demo
}
docker compose --env-file .env.demo -f compose.prod.yml up --build --wait
```

Open [the demo](http://127.0.0.1:3300) and create a local account. Choose the school garden subject and open **Study desk**. Ask
**How is rainwater stored?** or **වැසි ජලය ගබඩා කරන්නේ කෙසේද?** and open the
citation. Choose **Demo · School garden**, open **Paper Practice** and try the
MCQ and essay papers. The essay demo gives credit for matching rubric sentences.
Compose applies migrations and runs `python -m sample_data.seed` on startup.
Use `docker compose --env-file .env.demo -f compose.prod.yml down` to stop the demo.

## Architecture

```mermaid
flowchart LR
    Browser["Sinhala / English workspace"] --> Web["Next.js same-origin proxy"]
    Web --> API["FastAPI study, practice and auth"]
    API --> Postgres["PostgreSQL / pgvector"]
    API --> Redis["Redis memory, quota gateway and jobs"]
    Worker["ARQ expiry worker"] --> Redis
    Worker --> Postgres
    API --> Models["Ollama and BGE models / deterministic demo"]
    Browser -. "optional direct voice WebSocket" .-> API
    Source["Local PDF extraction and OCR"] --> Postgres
```

## Measured results

These are offline results on original fixtures with fake models. The regression
gate compares each language to its baseline with a 0.05 tolerance.
[Evaluation report](evals/reports/offline.json)

| Metric | Sinhala | English | Mixed |
| --- | ---: | ---: | ---: |
| Synthetic study cases | 5 | 5 | 3 |
| Recall@5 / MRR / correct citation rate | 1.00 | 1.00 | 1.00 |
| Synthetic grading MAE / Cohen's kappa | 0.00 / 1.00 | 0.00 / 1.00 | 0.00 / 1.00 |
| Synthetic guardrail pass rate | 1.00 | 1.00 | 1.00 |
| Ragas faithfulness / answer relevancy | TBD | TBD | TBD |
| Human grading MAE / Cohen's kappa | TBD | TBD | TBD |
| Whisper word error rate | TBD | TBD | — |

Run `python -X utf8 -m evals.runner --check` after installing `.[dev]`.
Real-model evaluation uses a manual Actions workflow and runs on original
fixtures. The human agreement and voice commands use local labelled samples.
[Evaluation commands](docs/local-development.md#reproduce-the-evaluation) · [Voice metrics](docs/voice-latency.md) · [Load tests](docs/load-test.md)

## Project guides

- [Local development, private PDF ingestion and model setup](docs/local-development.md)
- [Schema](docs/schema.md) · [Tutor graph](docs/tutor-graph.md) · [Observability](docs/observability.md)
- [GCP demo deployment](docs/deployment-gcp.md) · [LoRA experiment](experiments/finetune/README.md)

The current branch excludes the local papers and textbooks. Review the original
Git history before publishing a repository or bundle. [Data policy](docs/data-policy.md)
