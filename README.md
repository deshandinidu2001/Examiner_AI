# Examiner AI

Examiner AI is a Sinhala and English exam-prep project. The planned student workflow covers timed past papers, marking-scheme feedback, and textbook page references for missed points.

The current scaffold provides a FastAPI health endpoint, a bilingual Next.js preview, and local PostgreSQL and Redis services. See [AGENTS.md](AGENTS.md) for the feature roadmap and [data policy](docs/data-policy.md) for how to supply local material.

## Local setup

Install Python 3.11 or later, Node.js 20.19 or later, Git, and Docker Desktop with Linux containers and Compose. Run these commands from the repository root in PowerShell.

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
docker compose up -d --wait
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

CI installs dependencies and runs the same checks on synthetic inputs. Tests and builds use local dependencies and font files. They need neither service credentials nor the raw PDFs.
