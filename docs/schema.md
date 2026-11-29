# PostgreSQL schema

Revision `0001` initializes the 14 application tables, installs pgvector in the database, and seeds History (`history`) and Science (`science`) with Sinhala and English names.
Revision `0002` adds `document_pages` for page text, extraction provenance, and resumable processing.
Revision `0003` adds token counts and source, extraction, and embedding provenance to `textbook_chunks`.
Revision `0004` adds MCQ import status, the expected paper length, and question parse provenance.
Revision `0005` stores question topic confidence for chapter-based classification.
Revision `0006` adds refresh-token digests and atomic per-account daily request counters.
Revision `0007` records exam mode, the current position, and the active question interval.
Revision `0008` stores a generated question's model answer and reference chunk.
Revision `0009` adds cumulative per-account topic scores and backfills existing grades.

## Entity relationships

```mermaid
erDiagram
    direction LR
    SUBJECTS ||..o{ DOCUMENTS : owns
    SUBJECTS ||..o{ PAPERS : offers
    SUBJECTS ||..o{ TOPICS : defines
    SUBJECTS ||..o{ QUESTIONS : contains
    DOCUMENTS ||..o{ PAPERS : supplies_paper
    DOCUMENTS o|..o{ PAPERS : supplies_scheme
    DOCUMENTS ||..o{ TEXTBOOK_CHUNKS : contains
    DOCUMENTS ||--o{ DOCUMENT_PAGES : yields
    PAPERS o|..o{ QUESTIONS : contains
    TOPICS o|..o{ QUESTIONS : classifies
    QUESTIONS ||..o{ MCQ_OPTIONS : lists
    QUESTIONS ||..o{ RUBRIC_POINTS : defines
    USERS ||..o{ EXAM_SESSIONS : starts
    USERS ||..o{ REFRESH_TOKENS : rotates
    USERS ||..o{ DAILY_USAGE : consumes
    USERS o|..o{ LLM_USAGE : incurs
    PAPERS o|..o{ EXAM_SESSIONS : supplies
    EXAM_SESSIONS ||..o{ SESSION_ANSWERS : orders
    QUESTIONS ||..o{ SESSION_ANSWERS : receives
    MCQ_OPTIONS o|..o{ SESSION_ANSWERS : selected_in
    EXAM_SESSIONS ||..o| ATTEMPTS : produces
    ATTEMPTS ||..o{ GRADES : groups
    SESSION_ANSWERS ||..o{ GRADES : evaluated_in

    SUBJECTS {
        integer id PK
        string slug UK
        text name_en
        text name_si
    }
    DOCUMENTS {
        integer id PK
        integer subject_id FK
        string type
        integer year
        string language
        text path UK
        string sha256
        string status
    }
    DOCUMENT_PAGES {
        integer document_id PK, FK
        integer page_number PK
        string source_sha256
        string extraction_profile
        text text
        string method
        string language
        float quality_score
    }
    PAPERS {
        integer id PK
        integer subject_id FK
        integer document_id FK
        integer scheme_document_id FK
        integer year
        string type
        integer duration_minutes
        numeric total_marks
        string parse_status
        integer expected_question_count
    }
    TOPICS {
        integer id PK
        integer subject_id FK
        string slug
        text name
        string language
    }
    QUESTIONS {
        integer id PK
        integer paper_id FK
        integer subject_id FK
        integer topic_id FK
        integer number
        string part
        string type
        numeric marks
        string language
        text text
        string source
        text raw_text
        float parse_confidence
        float topic_confidence
        integer source_pdf_page
        text model_answer
        integer reference_chunk_id FK
    }
    MCQ_OPTIONS {
        integer id PK
        integer question_id FK
        integer position
        string label
        text text
        boolean is_correct
    }
    RUBRIC_POINTS {
        integer id PK
        integer question_id FK
        integer position
        text text
        numeric marks
    }
    TEXTBOOK_CHUNKS {
        integer id PK
        integer document_id FK
        text book
        text chapter
        text section
        integer pdf_page
        string printed_page
        integer position
        string language
        text text
        integer token_count
        string source_sha256
        string extraction_profile
        string embedding_profile
        vector embedding
        tsvector tsv
    }
    USERS {
        integer id PK
        string email
        text password_hash
        string preferred_language
        string role
        timestamp created_at
    }
    REFRESH_TOKENS {
        string digest PK
        integer user_id FK
        timestamp expires_at
    }
    DAILY_USAGE {
        integer user_id PK, FK
        date day PK
        integer requests
    }
    EXAM_SESSIONS {
        integer id PK
        integer user_id FK
        integer paper_id FK
        string timer_mode
        string mode
        integer current_position
        timestamp active_since
        integer per_question_seconds
        string on_expiry
        timestamp started_at
        timestamp deadline_at
        string status
    }
    SESSION_ANSWERS {
        integer id PK
        integer session_id FK
        integer question_id FK
        integer selected_option_id FK
        integer position
        text answer_text
        timestamp question_started_at
        timestamp question_deadline_at
        timestamp locked_at
        boolean flagged
        integer time_spent
    }
    ATTEMPTS {
        integer id PK
        integer session_id FK, UK
        numeric earned_marks
        numeric possible_marks
        timestamp created_at
    }
    GRADES {
        integer id PK
        integer attempt_id FK
        integer session_answer_id FK
        numeric awarded_marks
        numeric possible_marks
        jsonb feedback
        timestamp graded_at
    }
    LLM_USAGE {
        integer id PK
        integer user_id FK
        string provider
        string model
        string operation
        integer input_tokens
        integer output_tokens
        integer latency_ms
        numeric cost_usd
        timestamp created_at
    }
```

## Storage decisions

- **Documents.** Store the repository-relative path as the unique record key and index SHA-256 by subject. The same bytes can occur under separate paths with different year labels. Documents with an uncertain type can use `needs_review`. Language can be recorded after extraction.
- **Extracted pages.** The primary key uses document ID and 1-based PDF page number. Match `source_sha256` to the document checksum when reading current text. Extraction uses the recorded profile to decide whether to reuse a page. Method is `embedded` or `ocr`. The heuristic score ranges from 0 to 1.
- **Textbook retrieval.** Pin the dense embedding width to 1,024 for BGE-M3 and use a cosine HNSW index. Embeddings can be filled in batches. A stored `tsvector` generated with the `simple` configuration has a GIN index. PDF pages and per-page chunk positions start at 1. Printed page labels can contain text such as `iv`.
- **Index checkpoints.** Each chunk records its tokenizer count, document checksum, page extraction profile, and embedding model revision. A pending chunk has an empty embedding. The indexer preserves a completed vector when the passage text and embedding profile match.
- **Questions.** Past-paper questions identify a paper, question number, and subpart. Generated questions can belong directly to a subject. A partial unique index allows at most one correct MCQ option. The importer saves only MCQs with a single keyed option and records the source PDF page, raw block, and parse confidence. A paper is `ready` when all expected questions were imported, and `partial` while any are held for review.
- **Essay rubrics and topics.** Each rubric point has a stable position under its question. The importer persists points from a reviewed or parsed rubric when their marks sum to the associated question's marks. Chapter-derived topics are keyed within the subject. Topic classification can abstain or keep a reviewed topic with a confidence of 1.00.
- **Exams.** All deadlines use time zone-aware timestamps. Per-question mode stores a time limit and expiry rule. Ordered session answers identify the chosen questions for a paper or mixed practice. A composite foreign key ties a selected option to its own question. Marks use two decimal places, and score checks bound awarded marks by possible marks.
- **Languages.** Content uses `si`, `en`, or `mixed`. Account preferences use `si` or `en`. Ingestion and user-input code will apply NFC and preserve Sinhala zero-width joiners. The schema stores UTF-8 text and JSONB feedback.

## Migrate and verify

Run from the repository root in PowerShell. Alembic reads the `POSTGRES_*` settings from `.env` or the process environment. Create `.env` from `.env.example` when setting up a new checkout.

```powershell
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pytest --run-postgres
```

The integration tests use new temporary PostgreSQL databases and synthetic Sinhala content and embeddings. They cover an empty-database upgrade, repeat upgrade, ORM metadata comparison, downgrade and re-upgrade, and round trips through UTF-8 text, JSONB, vector distance, and text search. The default offline suite renders the Alembic DDL and checks the indexes and bilingual seed values.

To preview SQL without opening a database connection, use `.\.venv\Scripts\python.exe -X utf8 -m alembic upgrade head --sql`. A downgrade to `base` drops application tables and their data. The extension is managed independently on downgrade because other database objects can use it.
