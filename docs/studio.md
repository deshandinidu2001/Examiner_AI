# Interactive learning
The six registered Sinhala editions provide 99 chapter guides. Four additional Science lessons use reviewed crops. The existing guide has one cloze item, a written task and a page range. Preserve identifiers, page links, attempts and saved notes.

Use versioned lesson blocks derived from the current source checksum. Use PostgreSQL for student state and the existing lesson question links for scored checks. Keep private source material local. Verify six editions, all published IDs, quiz cardinality, mobile navigation, source availability and review scheduling before release.

## Local operator workflow

Run PowerShell from the repository root. Keep private material, OCR, generated files, reports and credentials outside Git. Configure the server environment in the ignored .env. Use original or synthetic fixtures in CI.

```powershell
docker compose up -d --wait
$py = '.\.venv\Scripts\python.exe'
& $py -m alembic upgrade head
& $py -m alembic check
& $py -m app.ingest.publish_guides
& $py -m app.ingest.publish_guides --apply
& $py -m app.ingest.studio_build
& $py -m app.ingest.studio_report
```

The guide installer expects the matching editions to have been extracted and indexed first. See learning-workflows.md. The block builder uses NFC text and the largest eligible embedded image on each page. It skips whole-page images and retains source links. Check diagram boundaries and OCR against the original. A block may contain several ideas or only an illustration. A table or formula may lose formatting.

In Admin, choose a subject and expand the list of lessons with fewer than ten MCQs. Select a lesson to inspect the content and linked question IDs. Changes to published lesson text require unpublishing and resaving the draft. Check references, factual content, language, diagrams, answers, explanations and written rubrics.

The following optional local operator commands use lesson 124 as an example. Use the ID from data/studio-coverage.csv. The AI step sends the lesson title and a bounded selection of textbook text to the configured Gemini model. It can incur charges. Use only authorized source material. Each draft requests an independent answer pass from the same model. This is an automated check and can miss errors. Review private JSON in data/studio before applying. Approval of generated material is a local CLI action.

```powershell
& $py -X utf8 -m app.ingest.studio_build --ai --lesson 124
& $py -X utf8 -m app.ingest.studio_publish --lesson 124
& $py -X utf8 -m app.ingest.studio_publish --lesson 124 --apply
& $py -X utf8 -m app.ingest.studio_report --strict
```

Use --ai --limit 3 for up to three uncached lessons. A quota failure stops the run. Resume after quota recovery. To replace a cached draft for one lesson use --ai --lesson 124 --regenerate. The publisher appends eligible items up to the target and preserves previously attached questions. Dry runs roll back. The strict report exits unsuccessfully for fewer than ten eligible MCQs or no written practice. The CSV identifies the shortfall by subject, grade, chapter and lesson ID. Counts measure available content. They do not certify educator approval.

Studio derives slides, recall prompts, transcript, notes and map branches when opened. Browser voice support varies. The student state table holds bookmark names, annotations, positions and card intervals per account and lesson. The unscored drill offers immediate feedback. Use the timed check to record marks and schedule mistakes. Completing reading does not change quiz scores. Reader position is scoped to a browser tab.

## Start and verify

Use separate PowerShell windows after starting Compose and migrating.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
.\.venv\Scripts\arq.exe app.exam.worker.WorkerSettings
npm.cmd --prefix apps/web run dev -- --port 8400
```

Open http://127.0.0.1:8400 and check http://127.0.0.1:8000/health. Check the worker log for successful sweep_exams jobs. Run the repository checks in AGENTS.md. Use EXAMINER_E2E_URL with EXAMINER_PREVIEW=1 to produce synthetic desktop and mobile previews in data/nav-24.png and data/nav-24m.png. Run the production build separately from the browser suite on memory-constrained machines.
