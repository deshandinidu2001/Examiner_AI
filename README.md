# Examiner AI

Examiner AI is a Sinhala and English exam-prep project. The planned student workflow covers timed past papers, marking-scheme feedback, and textbook page references for missed points.

The current scaffold provides a FastAPI health endpoint, a bilingual Next.js preview, and a read-only pipeline that inventories local PDFs and extracts Sinhala and English page text. See the [schema](docs/schema.md), [feature roadmap](AGENTS.md), and [data policy](docs/data-policy.md).

## Local setup

Install Python 3.11 or later, Node.js 20.19 or later, Git, and Docker Desktop with Linux containers and Compose. Run these commands from the repository root in PowerShell.

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
npm.cmd --prefix apps/web ci --no-audit
```

Start the API and web app in separate PowerShell terminals.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
$env:NEXT_TELEMETRY_DISABLED = '1'
npm.cmd --prefix apps/web run dev
```

Open the web preview at `http://127.0.0.1:3000`. The API liveness endpoint is `http://127.0.0.1:8000/health`.

## Inventory local PDFs

With Compose running and Alembic at head, run this command from the repository root.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.inventory
```

The command matches source folders to subject slugs case-insensitively, reads their files and a limited PDF sample, and upserts document metadata using the relative path and SHA-256. It writes the ignored `data/manifest.json` and a [metadata-only review report](docs/data-inventory.md). A rerun preserves existing database state for an unchanged path and checksum.

## Extract and review page text

Install Tesseract 5 for Windows and its Sinhala (`sin`) and English (`eng`) language files. Verify both with `tesseract --list-langs`. The extractor accepts `--tesseract` with the installation path if needed. [Tesseract installation](https://tesseract-ocr.github.io/tessdoc/Installation.html)

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.extract
```

Extraction uses PyMuPDF for embedded text and Tesseract for scans or suspect text. A weak OCR result triggers a second pass with adaptive thresholding. Extraction commits each page to PostgreSQL, and a rerun reuses pages for the same PDF checksum and extraction profile. For each complete document it exports a private JSON file under `data/extracted/`. The [quality report](docs/extraction-quality.md) lists document paths, aggregate scores, and PDF page numbers for review.

## Checks

```powershell
.\.venv\Scripts\python.exe scripts/check_repo_hygiene.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
$env:NEXT_TELEMETRY_DISABLED = '1'
npm.cmd --prefix apps/web run lint
npm.cmd --prefix apps/web test
npm.cmd --prefix apps/web run build
```

CI installs dependencies and runs the offline checks on synthetic inputs. To also test migrations and model round trips against the local Compose PostgreSQL service, run `.\.venv\Scripts\python.exe -m pytest --run-postgres` from the repository root. The integration tests create and remove temporary databases.
