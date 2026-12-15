# Local development and private corpus

Examiner AI is a Sinhala and English exam-prep project. The planned student workflow covers timed past papers, marking-scheme feedback, and textbook page references for missed points.


## Local setup

Install Python 3.11 or later, Node.js 22.13 or later, Git, and Docker Desktop with Linux containers and Compose. Run these commands from the repository root in PowerShell.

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

Open the web app at `http://127.0.0.1:3000`. For port 3300, run
`npm.cmd --prefix apps/web run dev -- --port 3300` in the web terminal.
Stop the demo web container first if it is using that port.
The API liveness endpoint is `http://127.0.0.1:8000/health`.

For timed practice, run `.\.venv\Scripts\arq.exe app.exam.worker.WorkerSettings` in another
terminal. Run Ollama and install the local study models before using chat, question
generation or essay grading. [Model setup](#ask-a-textbook-question)

Once PDFs are registered and extracted, **Library** lists the textbooks and
past papers whose files are available under their subject directories. Open a
document and use the page buttons to browse it. Study replies link directly to
the cited page. Select a subject or textbook topic in the message composer to
scope a new question.

## Inventory local PDFs

With Compose running and Alembic at head, run this command from the repository root.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.inventory
```

The command matches source folders to subject slugs case-insensitively, reads their files and a limited PDF sample, and upserts document metadata using the relative path and SHA-256. It writes the ignored `data/manifest.json` and a [metadata-only review report](data-inventory.md). A rerun preserves existing database state for an unchanged path and checksum.

## Extract and review page text

Install Tesseract 5 for Windows and its Sinhala (`sin`) and English (`eng`) language files. Verify both with `tesseract --list-langs`. The extractor accepts `--tesseract` with the installation path if needed. [Tesseract installation](https://tesseract-ocr.github.io/tessdoc/Installation.html)

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.extract
```

Extraction uses PyMuPDF for embedded text and Tesseract for scans or suspect text. A weak OCR result triggers a second pass with adaptive thresholding. Extraction commits each page to PostgreSQL, and a rerun reuses pages for the same PDF checksum and extraction profile. For each complete document it exports a private JSON file under `data/extracted/`. The [quality report](extraction-quality.md) lists document paths, aggregate scores, and PDF page numbers for review.

## Index extracted textbooks

Install the local indexing dependencies. The CUDA example uses PyTorch 2.14.1 with CUDA 12.6 on Windows. For CPU indexing, install the same version from `https://download.pytorch.org/whl/cpu`. [PyTorch installation](https://pytorch.org/get-started/previous-versions/)

```powershell
.\.venv\Scripts\python.exe -m pip install 'torch==2.14.1' --index-url 'https://download.pytorch.org/whl/cu126'
.\.venv\Scripts\python.exe -m pip install -e '.[dev,index]'
$modelFiles = @(
    'config.json', 'pytorch_model.bin', 'tokenizer.json', 'tokenizer_config.json',
    'sentencepiece.bpe.model', 'special_tokens_map.json'
)
.\.venv\Scripts\hf.exe download BAAI/bge-m3 @modelFiles --revision 5617a9f61b028005a4858fdac845db406aefb181 --local-dir 'models/bge-m3'
```

The checkpoint is about 2.27 GB. Its directory is ignored by Git. Once it is downloaded, inference and tokenization use local files. [BGE-M3 model card](https://huggingface.co/BAAI/bge-m3)

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.index_textbooks
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.index_textbooks --spot-check
```

The indexer prefers CUDA when available. `--batch-size` sets the number of pending chunks per checkpoint. The index preserves 1-based PDF page references, uses observed chapter and section headings when available, and splits longer text into overlapping token windows. Printed labels require corroborating OCR evidence. Add `--seed 42` to reproduce a spot check. To inspect the sampled text locally, add `--show-text` and redirect the output to `data/textbook-spot-check.txt`.

## Parse MCQ papers and answer keys

Run the importer after inventory, page extraction, and installation of the API dependencies. It processes up to three matched paper and scheme pairs per subject.

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.parse_mcq
```

The importer recognizes numeric, Latin, and Sinhala option sequences. It joins each question to its marking key by question number. A private reviewed correction can list multiple accepted choices when the scheme explicitly grants alternate credit. The optional local Ollama fallback handles unusual option delimiters after regex parsing, with a source check for every returned stem and option. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

```powershell
ollama pull qwen3:4b
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.parse_mcq --llm-model qwen3:4b
```

The importer creates the ignored `data/corrections.yaml` on its first run. Key `papers` by paper document ID and use 1-based option positions. For scanned marking grids, verify the page and each answer against the scheme before entering a key. This example uses synthetic IDs and answers.

```yaml
papers:
  101:
    scheme_document_id: 102
    scheme_pdf_page: 5
    question_pages: [1, 2, 3, 4]
    answers: {1: 2, 2: 4}
    withhold: [3]
```

Use `page_transcripts` to replace OCR text for selected PDF pages. For an individual correction, `questions` maps the question number to `source_pdf_page`, `stem`, and the ordered list of `options` with `label` and `text`. When reviewed page ranges are present in `verified_page_starts`, a keyed item can use the exact paper page if OCR is incomplete. Rerun the importer to apply changes. The local O/L defaults are 40 questions, four choices, one mark per question, and a 60-minute duration. Every item needs a verified key and either usable text or a reviewed PDF page for the paper to be marked ready. [History review](parse-review-mcq-history.md) · [Science review](parse-review-mcq-science.md)

## Parse essay papers, rubrics, and topics

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.parse_essay
```

The importer handles question numbers and marked subparts. It stores a rubric only when the scored points match the question marks. The review reports list missing prompts, missing rubrics, and mark mismatches with numeric metadata. [History essay review](parse-review-essay-history.md) · [Science essay review](parse-review-essay-science.md)

In `data/corrections.yaml`, `essay_papers` uses paper document IDs. Set `paper_pages` and `scheme_pages` to the verified Part II PDF pages. Where OCR repeats question numbers, use `paper_numbers` or `scheme_numbers` to identify which numbers begin on each page. `paper_transcripts` can replace a page's OCR text. Add a `parts` entry with `number`, `part`, `source_pdf_page`, `stem`, `marks` and an optional `rubric` list of `text` and `marks` for a reviewed correction. Set `total_marks` to the official paper total when verified. These values stay in the private corrections file.

Topic tagging uses textbook chapters supported by at least two pages and compares the question with section headings and chapter text within its subject. Uncertain entries stay unassigned. `--topic-model qwen3:4b` enables the local structured fallback. `topic_overrides` maps a question ID to a confirmed topic ID for the same subject. Confidence values identify how a match was made and serve as review signals.

## Ask a textbook question

Build the textbook index first and download the pinned reranker. Study Desk searches the local index regardless of the selected answer model. The **AI model** menu is shared by Study Desk, Tutor mode and textbook question generation.

Set `GEMINI_API_KEY` in the ignored `.env` to enable the Gemini models. The default is `gemini-3.5-flash-lite` when the key is configured. You can set `GEMINI_STUDY_MODEL` to another listed Gemini model or select **Local (Ollama)** in the app for private local inference. Restart the API after changing your key. Gemini requests send the redacted study question and relevant textbook excerpts to Google's API. Textbook question generation also validates the drafted answer and rubric before it saves the question. [Google model catalog](https://aistudio.google.com/docs/models) · [BAAI reranker model card](https://huggingface.co/BAAI/bge-reranker-v2-m3)

```powershell
.\.venv\Scripts\hf.exe download BAAI/bge-reranker-v2-m3 config.json model.safetensors sentencepiece.bpe.model special_tokens_map.json tokenizer.json tokenizer_config.json --revision 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e --local-dir 'models/bge-reranker-v2-m3'
ollama pull qwen3:4b
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

Use the web study desk or send an authenticated `POST /ask` with `question` and optional `subject`, `language`, and `model` fields. Responses arrive as server-sent events with `status`, `citations`, `delta`, and `done`. A citation includes the textbook document ID, PDF page, and printed page when available. The service checks that a cited quote appears in the retrieved passage before streaming the answer.

Type Sinhala, Singlish such as `gamikayan kiyanne kuda`, or English in the Study Desk composer. The selected model converts recognized Singlish into Sinhala script for textbook search, including messages that mix Sinhala script with Singlish. The conversation keeps the original wording, and replies to these questions are in Sinhala by default. API callers can set `language` to choose the reply language explicitly.

Common abbreviations such as `mnd` are expanded when the meaning is clear. If the first search for a converted Singlish question cannot produce a verified answer, Study Desk tries one alternate Sinhala phrasing with the same subject and topic filters. The reply must pass the same quote and claim checks.

```powershell
curl.exe -N -H "Authorization: Bearer $accessToken" -H "Content-Type: application/json" -d '{"question":"What is evaporation?","subject":"science","language":"en"}' http://127.0.0.1:8000/ask
.\.venv\Scripts\python.exe -X utf8 -m evals.smoke
```

The smoke run uses ten original fixtures and checks five Sinhala and five English citations with fake models.

## Configure accounts

Set `AUTH_JWT_SECRET` to a randomly generated secret of at least 32 bytes in the ignored root `.env`. Keep `AUTH_SECURE_COOKIE=false` for loopback HTTP and set it to `true` for HTTPS deployments.

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[dev,index]'
.\.venv\Scripts\python.exe -m alembic upgrade head
npm.cmd --prefix apps/web ci --no-audit
npm.cmd --prefix apps/web run dev
```

Start the API and open the web app at `http://127.0.0.1:3000` or the port shown by Next.js. Register an account, choose the language, and select a textbook source to open its cited PDF page. The browser restores a valid session through a same-origin HttpOnly refresh cookie. The default study budget is 40 requests per account per UTC day.

### Add subjects and PDFs in Admin

Grant administrator access to your registered account from the local repository root. Replace the example address with your account email.

```powershell
.\.venv\Scripts\python.exe -m app.admin_account 'you@example.com'
```

Sign out and back in, then open **Admin**. Add the subject with its English and Sinhala names and a lowercase slug. Upload each PDF with its subject and document type. Past papers and marking schemes need the same printed year. All uploads are limited to 50 MB and stored locally under ignored `data/uploads/`. Process each PDF in the panel. When both documents for a unique subject and year have been processed, the panel reports how many MCQs and essay parts could be imported.

Run the [ARQ worker](#local-setup) during processing. Install Tesseract with Sinhala and English language data for scanned pages. Textbook indexing also requires the [local BGE-M3 model](#index-extracted-textbooks). Authenticated students can open processed past papers and textbooks in the Library.

Add `GEMINI_API_KEY` to the ignored `.env` and restart the API and worker before using the Gemini option. Leave the checkbox clear for local processing. Selecting it allows the worker to send unresolved MCQ OCR excerpts to Gemini for transcription.

## Run timed practice

Start PostgreSQL and Redis with Compose. Apply the migrations, then run the API and worker in separate terminals.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
.\.venv\Scripts\arq.exe app.exam.worker.WorkerSettings
```

Authenticated clients can list eligible papers at `GET /exam/papers` and create a session at `POST /sessions`. Set the paper or practice subject, question count, and timer options when creating the session. `GET /sessions/{id}` restores the recorded answers and deadlines. Saves go to `PUT /sessions/{id}/answers/{qid}`. The `advance`, `submit`, and `result` endpoints control navigation and results.

The total timer allows free navigation. Per-question mode can lock and advance or warn and leave navigation available. The server accepts answer saves within a five-second total grace and a two-second grace for lock-mode questions. A scheduled worker submits expired sessions. Results show marks, question time, and topic scores.

Open **Timed practice** in the web app. Select a paper or topic, review the timer summary, and start the session. MCQ selections and flags save immediately. Essay drafts save every 12 seconds and before moving or submitting. Refreshing the page resumes the stored session.

```powershell
npm.cmd --prefix apps/web exec -- playwright install chromium
npm.cmd --prefix apps/web run test:e2e
```

The browser smoke uses original questions and a deterministic API fixture. PostgreSQL integration tests exercise the live server-side clocks and saved response logic.

## Grade essay answers

Timed MCQ and essay papers open on the left with the answer controls on the right. On phones, the paper sits above the answers. After submission, **Review answer** shows the accepted choices and the topic for a missed MCQ. A match shows the book, available chapter and section labels, and a checked quotation with a link to its PDF page. A related passage is labeled separately when it teaches the topic without directly supporting the key. The app uses configured Gemini models for this lookup. When the stored text is incomplete, Gemini can read an image of the original question page to guide the search. The marking scheme still determines the score. Essay feedback shows missed rubric points and links to the available textbook locations.

Start the local Ollama model and install Tesseract with `sin` and `eng`. Upload a PNG or JPEG under 8 MB from the essay editor. Review the transcribed text and edit it before submission. The original image is handled for this request, and the editor saves the resulting text as the answer.

On submission, the UI requests `POST /sessions/{id}/grade` for essays. The results show points earned, missed points, supporting quotes, and a rubric-based reference answer. A missed point can open a textbook page when retrieval supports it. The endpoint can be retried from results. To record human marks for evaluation, copy the CSV header to an ignored file under `data/`. [Human marking template](../evals/datasets/grading_human.csv)

## Choose and generate practice questions

Choose **Timed practice → Multiple choice → Topic practice** to practise original MCQs by subject. The topic list counts the eligible questions under the selected year and origin. The session opens each original PDF page and displays the printed question number alongside the session position. The stored marking key determines the score.

In **Timed practice → Multiple choice → Lecture topic**, choose a subject and one of its topics. All years with eligible questions for that topic are checked initially. Clear any years you want to skip. Practice includes every keyed past-paper MCQ for that topic in the checked years, grouped by paper from newest to oldest. The setup calculates the total from the selected questions. Essay lecture practice keeps its text search.

Past-paper MCQs use a focused view when the original question's crop is recorded in the ignored `data/mcq-focus.json` file. The original PDF preserves the printed wording, choices, tables, and figures. The answer pane shows the printed question number and saves answers by their stored printed positions. **Read the original paper question** returns to the source page and outlines the question when its regions are available. The next question restores focus. Papers without reviewed regions open at the recorded PDF page.

The crop file maps PDF SHA-256 to one-based PDF page to printed question number. Each entry holds one or more rectangles with `left`, `top`, `right`, and `bottom` coordinates in thousandths of that page's displayed width and height. Related instructions and diagrams can use a separate rectangle. Verify the whole stem and all choices against the original before adding a region. Keep the file private with the source corpus.

The local topic pass assigned one primary topic to all 240 keyed MCQs in the six available papers, covering History 2023–2025 and Science 2021, 2024 and 2025. The subject catalog limits Gemini to named History and Science topics. It reads only the relevant past-paper page for each group of questions. Classification accuracy has yet to be measured against a human-labeled set. Questions with uncertain classifications can still be taken in their original paper.

Run the report first to preview assignment coverage. With the configured Gemini key, use `--apply` to store topic tags. Add `--only-unassigned` after importing more papers to skip questions already grouped in the catalog. These commands preserve paper IDs, wording, and answer keys.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.mcq_topics
.\.venv\Scripts\python.exe -X utf8 -m app.ingest.mcq_topics --apply --only-unassigned
```

Use past papers by year, select a topic, enter a lecture phrase, or build mixed practice within a subject. Filter practice by question origin and, for past questions, by year. Only questions with eligible answer keys or rubrics appear in the builder.

In essay practice, choose **Generate a textbook question** after selecting a subject and a practice source. `POST /practice/generate` checks that the model answer and rubric excerpts are present in the indexed source. A verified question is labelled generated and carries a textbook page link. The generated question is selected when you start practice.

## Continue a study conversation

Follow-up questions use recent answered turns to resolve references. Pass the same `conversation_id` to `POST /ask` to continue a conversation. The web app assigns it for each conversation. Redis stores four recent turns and a redacted summary for one hour. The study service screens out-of-scope requests and checks claims against sources before it streams an answer.

Open **Progress** to see recent attempts and topic accuracy. PostgreSQL updates the topic totals as quiz and essay grades are recorded. The offline test suite checks 30 original Sinhala and English injection cases. [Safety fixtures](../evals/datasets/injection.jsonl)

Select **Tutor mode** in the Study tab to get a suggested practice question for a weak topic or ask for a cited explanation. The authenticated `POST /agent/chat` endpoint also streams the tutor's tool events. [Tutor graph and endpoint](tutor-graph.md)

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

## Reproduce the evaluation

The offline fixture uses fake models and original passages. It gates regressions above
0.05 per language and metric. Run `python -X utf8 -m evals.runner --check` from the
repository root. The [offline report](../evals/reports/offline.json) records the sample sizes.

| Metric | Sinhala | English | Mixed |
| --- | ---: | ---: | ---: |
| Synthetic study cases | 5 | 5 | 3 |
| Recall@5 / MRR / correct citation rate | 1.00 | 1.00 | 1.00 |
| Synthetic grading MAE / Cohen’s kappa | 0.00 / 1.00 | 0.00 / 1.00 | 0.00 / 1.00 |
| Synthetic guardrail pass rate | 1.00 | 1.00 | 1.00 |
| Ragas faithfulness / answer relevancy | TBD | TBD | TBD |
| Human grading MAE / Cohen’s kappa | TBD | TBD | TBD |

The manual Real-model evaluation workflow uses the `OPENAI_API_KEY` Actions secret and
the `EVAL_ANSWER_MODEL`, `EVAL_JUDGE_MODEL`, and `EVAL_EMBEDDING_MODEL` repository variables.
It uploads aggregate metrics from the original fixture. For human agreement, install
`.[eval]`, fill the [CSV template](../evals/datasets/grading_human.csv) in ignored `data/`,
then run `python -X utf8 -m evals.runner --human data/grading_human.csv`. Each row must
match an existing graded question in the local database.

### Gemini OCR fallback

Set `GEMINI_API_KEY` in the ignored root `.env` file. When you have permission
to send the paper’s OCR text to Google, run
`python -m app.ingest.parse_mcq --gemini`. The importer sends one unresolved
OCR question block at a time. Source checks require copied choices, and the
marking scheme remains the answer key. The local workflow omits the flag.
[Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)
