import re
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import pymupdf
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.ingest.bge_m3 import BgeM3
from app.ingest.essay_corrections import EssayPaperCorrection
from app.ingest.extract import Source, extract_document
from app.ingest.index_textbooks import index_textbooks
from app.ingest.mcq_corrections import PaperCorrection, load_corrections
from app.ingest.mcq_gemini import GeminiMcqLLM
from app.ingest.ocr import Tesseract
from app.ingest.parse_essay import plan_essay, save_essay
from app.ingest.parse_mcq import plan_paper, save_paper
from app.ingest.parse_sources import (
    SourceParseError,
    document_pages,
    extracted_sources,
    pdf_parse_lock,
    verify_source,
)
from app.llm.gemini import GeminiSettings
from app.models import Document, Subject

UPLOAD_ROOT = Path("data/uploads")
MAX_PDF_BYTES = 50_000_000


class UploadError(Exception):
    """An uploaded document cannot be registered or processed."""


def upload_path(root: Path, subject: str, relative: Path) -> Path | None:
    if (
        relative.is_absolute() or len(relative.parts) != 5
        or relative.parts[:3] != ("data", "uploads", subject)
        or ".." in relative.parts or relative.suffix.casefold() != ".pdf"
        or not re.fullmatch(r"[a-f0-9]{32}", relative.parts[3])
    ):
        return None
    target = root / relative
    return target if target.resolve() == target else None


def register_pdf(
    db: Session, root: Path, subject: Subject, kind: str, year: int | None,
    filename: str, content: bytes,
) -> Document:
    if len(content) > MAX_PDF_BYTES:
        raise UploadError("The PDF exceeds the 50 MB upload limit.")
    if not content.startswith(b"%PDF-"):
        raise UploadError("Choose a valid PDF file.")
    try:
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            if not pdf.page_count or pdf.needs_pass:
                raise UploadError("Choose a PDF with readable pages and no password.")
    except (RuntimeError, ValueError) as exc:
        raise UploadError("Choose a valid PDF file.") from exc

    digest = sha256(content).hexdigest()
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"examiner-upload:{subject.id}"))))
    existing = db.scalar(select(Document).where(
        Document.subject_id == subject.id, Document.type == kind,
        Document.year == year, Document.sha256 == digest,
        Document.path.startswith(UPLOAD_ROOT.as_posix() + "/"),
    ))
    if existing and upload_path(root, subject.slug, Path(existing.path)):
        target = root / existing.path
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        return existing
    original = filename.replace("\\", "/").rsplit("/", 1)[-1]
    stem = re.sub(r"[^\w .()-]", "_", Path(original).stem).strip(" .")[:90] or "Document"
    relative = UPLOAD_ROOT / subject.slug / uuid4().hex / f"Upload {stem}.pdf"
    target = upload_path(root, subject.slug, relative)
    if target is None:
        raise UploadError("The configured upload location is unavailable.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(content)
    record = Document(
        subject_id=subject.id, type=kind, year=year, path=relative.as_posix(),
        sha256=digest, status="pending",
    )
    db.add(record)
    db.flush()
    return record


def process_material(root: Path, engine: Engine, document_id: int, gemini: bool) -> dict:
    with Session(engine) as db:
        row = db.execute(select(Document, Subject.slug).join_from(Document, Subject).where(
            Document.id == document_id
        )).one_or_none()
        if row is None or upload_path(root, row.slug, Path(row.Document.path)) is None:
            raise UploadError("Uploaded document not found.")
        doc = row.Document

    with pdf_parse_lock(engine) as connection:
        source = Source(doc.id, row.slug, doc.path, doc.sha256)
        quality = extract_document(root, engine, source, Tesseract("tesseract"), workers=2)
        if quality.error or quality.failed_pages:
            raise UploadError("PDF extraction failed. Check the PDF and local Sinhala OCR setup.")
        if doc.type != "textbook":
            papers = [
                item for item in extracted_sources(connection)
                if (item.subject_id, item.year) == (doc.subject_id, doc.year)
            ]
            candidates = [item for item in papers if item.type == "paper"]
            keys = [item for item in papers if item.type == "scheme"]
            if len(candidates) != 1 or len(keys) != 1:
                return {"stage": "waiting_for_pair", "pages": quality.total}
            paper, scheme = candidates[0], keys[0]
            corrections = load_corrections(root / "data/corrections.yaml")
            paper_pages = document_pages(connection, paper)
            scheme_pages = document_pages(connection, scheme)
            model = GeminiMcqLLM(GeminiSettings()) if gemini else None
            mcq = plan_paper(
                paper, scheme, paper_pages, scheme_pages,
                corrections.papers.get(paper.id, PaperCorrection()), model,
            )
            essay = plan_essay(
                paper, scheme, paper_pages, scheme_pages,
                corrections.essay_papers.get(paper.id, EssayPaperCorrection()),
            )
            with Session(engine) as db, db.begin():
                verify_source(db, paper)
                verify_source(db, scheme)
                saved_mcq = save_paper(db, mcq)
                saved_essay = save_essay(db, essay)
            return {
                "stage": "parsed", "pages": quality.total, "mcq": len(saved_mcq),
                "expected": mcq.correction.expected_questions, "essays": len(saved_essay),
            }

    from app.routers.study import StudySettings

    settings = StudySettings()
    model = BgeM3(settings.study_models_dir / "bge-m3", settings.study_embedding_device)
    results = index_textbooks(engine, model, batch_size=4, document_id=doc.id)
    if not results:
        raise SourceParseError("The textbook could not be indexed.")
    return {"stage": "indexed", "pages": quality.total}
