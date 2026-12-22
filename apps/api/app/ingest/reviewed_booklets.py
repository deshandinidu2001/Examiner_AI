"""Register reviewed written-paper layouts for timed booklet practice."""

from argparse import ArgumentParser
from hashlib import file_digest
from pathlib import Path
from typing import Literal

import pymupdf
from pydantic import BaseModel, Field, PositiveInt, TypeAdapter
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.parse_sources import extracted_sources, pdf_parse_lock, verify_source
from app.models import Document, Paper
from app.routers.auth import textbook_file


class ReviewedBooklet(BaseModel):
    paper: PositiveInt
    scheme: PositiveInt
    paper_sha: str = Field(pattern=r"^[a-f0-9]{64}$")
    scheme_sha: str = Field(pattern=r"^[a-f0-9]{64}$")
    section: Literal["whole", "written", "part_ii"]
    paper_pages: list[PositiveInt] = Field(min_length=1, max_length=36)
    scheme_pages: list[PositiveInt] = Field(min_length=1, max_length=36)
    minutes: PositiveInt
    count: int = Field(gt=0, le=99)
    marks: PositiveInt


def verify_pdf(path: Path, sha: str, pages: list[int]) -> None:
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != sha:
            raise ValueError(f"{path.name} differs from the reviewed PDF.")
    with pymupdf.open(path) as pdf:
        if pages != sorted(set(pages)) or pages[-1] > len(pdf):
            raise ValueError(f"{path.name} has an invalid page selection.")


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    rows = TypeAdapter(list[ReviewedBooklet]).validate_json(args.manifest.read_bytes())
    if len({row.paper for row in rows}) != len(rows):
        parser.error("A paper is listed more than once.")
    engine = create_engine(DatabaseSettings().url())
    with pdf_parse_lock(engine) as connection:
        sources = {source.id: source for source in extracted_sources(connection)}
        with Session(engine) as db, db.begin():
            for row in rows:
                paper, scheme = sources[row.paper], sources[row.scheme]
                if (
                    paper.type != "paper"
                    or scheme.type != "scheme"
                    or (paper.year, paper.subject_id) != (scheme.year, scheme.subject_id)
                ):
                    raise ValueError("The paper and scheme must match.")
                for source, sha, pages in (
                    (paper, row.paper_sha, row.paper_pages),
                    (scheme, row.scheme_sha, row.scheme_pages),
                ):
                    verify_source(db, source)
                    if source.sha256 != sha:
                        raise ValueError(f"Document {source.id} needs to be reviewed again.")
                    document = db.get(Document, source.id)
                    verify_pdf(
                        textbook_file(Path.cwd().resolve(), source.subject, document.path),
                        sha,
                        pages,
                    )
                existing = db.scalar(
                    select(Paper).where(Paper.document_id == paper.id, Paper.type == "essay")
                )
                if existing and existing.reviewed_booklet is None:
                    raise ValueError(f"Document {paper.id} already has a different essay layout.")
                if args.apply:
                    reviewed = existing or Paper(
                        document_id=paper.id,
                        type="essay",
                        subject_id=paper.subject_id,
                        year=paper.year,
                    )
                    reviewed.scheme_document_id = scheme.id
                    reviewed.duration_minutes = row.minutes
                    reviewed.expected_question_count = row.count
                    reviewed.total_marks = row.marks
                    reviewed.reviewed_booklet = row.model_dump(
                        include={
                            "paper_sha",
                            "scheme_sha",
                            "section",
                            "paper_pages",
                            "scheme_pages",
                        }
                    )
                    db.add(reviewed)
                print(paper.subject, paper.year, row.section, row.minutes)


if __name__ == "__main__":
    main()
