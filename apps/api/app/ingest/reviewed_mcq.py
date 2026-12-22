"""Publish complete, reviewed keys against the original question pages."""

from argparse import ArgumentParser
from hashlib import file_digest
from pathlib import Path

from pydantic import BaseModel, Field, PositiveInt, TypeAdapter
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.mcq_corrections import PaperCorrection
from app.ingest.parse_mcq import PaperPlan, ReadyQuestion, save_paper
from app.ingest.parse_sources import (
    Source,
    extracted_sources,
    pdf_parse_lock,
    verify_source,
)
from app.models import Document
from app.routers.auth import textbook_file


class ReviewedKey(BaseModel):
    paper: PositiveInt
    scheme: PositiveInt
    paper_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    scheme_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    correction: PaperCorrection


def reviewed_plan(entry: ReviewedKey, paper: Source, scheme: Source) -> PaperPlan:
    key = entry.correction
    if (
        (paper.id, scheme.id) != (entry.paper, entry.scheme)
        or paper.type != "paper"
        or scheme.type != "scheme"
        or (paper.subject_id, paper.year) != (scheme.subject_id, scheme.year)
        or (paper.sha256, scheme.sha256) != (entry.paper_sha256, entry.scheme_sha256)
    ):
        raise ValueError("The reviewed sources do not match the extracted paper and scheme.")
    if (
        set(key.answers) != set(range(1, key.expected_questions + 1))
        or key.withhold
        or not key.scheme_pdf_page
        or not key.verified_page_starts
        or not set(key.verified_page_starts.values()) <= set(key.question_pages)
    ):
        raise ValueError("Review every answer and map every question to its printed PDF page.")

    starts = sorted(key.verified_page_starts.items())
    if [page for _, page in starts] != sorted(set(key.verified_page_starts.values())):
        raise ValueError("Each question group must start on a later PDF page.")
    questions = {}
    for number, answer in sorted(key.answers.items()):
        accepted = [answer] if isinstance(answer, int) else answer
        page = next(page for first, page in reversed(starts) if first <= number)
        questions[number] = ReadyQuestion(
            number, page, None, "", accepted[0], 1.0, tuple(accepted[1:]), key.option_count
        )
    return PaperPlan(paper, scheme, key, questions)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    entries = TypeAdapter(list[ReviewedKey]).validate_json(args.manifest.read_bytes())
    if len({row.paper for row in entries}) != len(entries):
        parser.error("The manifest lists a paper more than once.")
    engine = create_engine(DatabaseSettings().url())
    with pdf_parse_lock(engine) as connection:
        sources = {row.id: row for row in extracted_sources(connection)}
        with Session(engine) as session, session.begin():
            for entry in entries:
                plan = reviewed_plan(entry, sources[entry.paper], sources[entry.scheme])
                for source in (plan.source, plan.scheme):
                    verify_source(session, source)
                    document = session.get(Document, source.id)
                    path = textbook_file(Path.cwd().resolve(), source.subject, document.path)
                    with path.open("rb") as stream:
                        if file_digest(stream, "sha256").hexdigest() != source.sha256:
                            raise ValueError(f"PDF {source.id} differs from the reviewed file.")
                    from app.ingest.parse_sources import document_pages

                    pages = document_pages(connection, source)
                    needed = (
                        plan.correction.question_pages
                        if source == plan.source
                        else [plan.correction.scheme_pdf_page]
                    )
                    if not set(needed) <= pages.keys():
                        raise ValueError(f"Reviewed page is absent from PDF {source.id}.")
                if args.apply:
                    save_paper(session, plan)
                print(plan.source.subject, plan.source.year, len(plan.questions))


if __name__ == "__main__":
    main()
