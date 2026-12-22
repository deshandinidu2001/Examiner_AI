from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.essay_corrections import EssayPaperCorrection
from app.ingest.mcq_corrections import load_corrections
from app.models import Document, Paper, Subject
from app.schemas.booklet import Booklet


@lru_cache(maxsize=2)
def layouts(path: Path, modified: int) -> dict[int, EssayPaperCorrection]:
    return load_corrections(path).essay_papers


def matched_pair(db: Session, paper: Paper) -> tuple[Document, Document] | None:
    source = db.get(Document, paper.document_id)
    scheme = db.get(Document, paper.scheme_document_id) if paper.scheme_document_id else None
    if (
        not source
        or not scheme
        or source.type != "paper"
        or scheme.type != "scheme"
        or any(
            doc.year != paper.year
            or doc.subject_id != paper.subject_id
            or doc.status != "extracted"
            for doc in (source, scheme)
        )
    ):
        return None
    return source, scheme


def prepare_booklet(db: Session, paper: Paper) -> dict:
    pair = matched_pair(db, paper)
    if not pair:
        raise HTTPException(422, "A matched paper and marking scheme are required.")
    source, scheme = pair
    reviewed = paper.reviewed_booklet
    current_shas = (source.sha256, scheme.sha256)
    if reviewed and (reviewed["paper_sha"], reviewed["scheme_sha"]) != current_shas:
        raise HTTPException(422, "Review the new paper and scheme before starting practice.")
    subject = db.scalar(select(Subject.slug).where(Subject.id == paper.subject_id))
    path = Path("data/corrections.yaml")
    layout = layouts(path, path.stat().st_mtime_ns).get(source.id) if path.is_file() else None
    pages = {
        number: page
        for page, numbers in (layout.paper_numbers if layout else {}).items()
        for number in numbers
    }
    paper_pages = reviewed["paper_pages"] if reviewed else (layout.paper_pages if layout else [])
    first = min(paper_pages, default=1)
    maps = []
    if subject == "history" and layout and layout.paper_pages:
        # The two map inserts immediately follow the reviewed Part II pages.
        maps = [max(layout.paper_pages) + offset for offset in (1, 2)]
    scheme_pages = reviewed["scheme_pages"] if reviewed else (layout.scheme_pages if layout else [])
    public = Booklet(
        subject=subject,
        section=reviewed["section"] if reviewed else "part_ii",
        count=paper.expected_question_count or max(pages, default=0),
        start_page=first,
        pages=pages,
        maps=maps,
        scheme_start=min(scheme_pages, default=1),
    )
    return {
        **public.model_dump(mode="json"),
        "scheme_id": scheme.id,
        "paper_pages": paper_pages,
        "scheme_pages": scheme_pages,
        "paper_sha": source.sha256,
        "scheme_sha": scheme.sha256,
    }
