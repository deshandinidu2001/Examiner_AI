import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage, Subject


class SourceParseError(Exception):
    """The source or configuration cannot safely be used for parsing."""


@dataclass(frozen=True, slots=True)
class Source:
    id: int
    subject_id: int
    subject: str
    year: int
    type: str
    sha256: str
    language: str | None


@contextmanager
def pdf_parse_lock(engine: Engine) -> Iterator[Connection]:
    lock = func.hashtext("examiner_ai.pdf_extraction")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        if not connection.scalar(select(func.pg_try_advisory_lock(lock))):
            raise SourceParseError("Another extraction or parsing run is active.")
        try:
            yield connection
        finally:
            connection.execute(select(func.pg_advisory_unlock(lock)))


def extracted_sources(connection: Connection) -> list[Source]:
    rows = connection.execute(
        select(
            Document.id,
            Document.subject_id,
            Subject.slug,
            Document.year,
            Document.type,
            Document.sha256,
            Document.language,
        )
        .join_from(Document, Subject)
        .where(
            Document.type.in_(("paper", "scheme")),
            Document.status == "extracted",
            Document.year.is_not(None),
        )
    )
    sources = [Source(*row) for row in rows]
    if any(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", source.subject) is None for source in sources):
        raise SourceParseError("Extracted documents use an invalid subject slug.")
    return sources


def pair_sources(
    sources: Sequence[Source], overrides: Mapping[int, int | None]
) -> list[tuple[Source, Source]]:
    by_id = {source.id: source for source in sources}
    duplicates = Counter((source.subject_id, source.type, source.sha256) for source in sources)
    schemes: dict[tuple[int, int], list[Source]] = defaultdict(list)
    for source in sources:
        if source.type == "scheme":
            schemes[source.subject_id, source.year].append(source)
    papers = sorted(
        (source for source in sources if source.type == "paper"),
        key=lambda source: (source.subject, source.id not in overrides, -source.year, source.id),
    )
    pairs = []
    counts: Counter[int] = Counter()
    for paper in papers:
        if counts[paper.subject_id] == 3:
            continue
        scheme_id = overrides.get(paper.id)
        if scheme_id:
            scheme = by_id.get(scheme_id)
            if scheme is None or (scheme.subject_id, scheme.year, scheme.type) != (
                paper.subject_id,
                paper.year,
                "scheme",
            ):
                raise SourceParseError(f"Paper document {paper.id} has an invalid scheme override.")
        else:
            possible = schemes[paper.subject_id, paper.year]
            if len(possible) != 1 or duplicates[paper.subject_id, paper.type, paper.sha256] > 1:
                continue
            scheme = possible[0]
            if duplicates[scheme.subject_id, scheme.type, scheme.sha256] > 1:
                continue
        counts[paper.subject_id] += 1
        pairs.append((paper, scheme))
    return pairs


def document_pages(connection: Connection, source: Source) -> dict[int, str]:
    rows = connection.execute(
        select(DocumentPage.page_number, DocumentPage.text, DocumentPage.extraction_profile)
        .where(DocumentPage.document_id == source.id, DocumentPage.source_sha256 == source.sha256)
        .order_by(DocumentPage.page_number)
    ).all()
    if (
        not rows
        or len({row.extraction_profile for row in rows}) != 1
        or [row.page_number for row in rows] != list(range(1, len(rows) + 1))
    ):
        raise SourceParseError(f"Complete page extraction for document {source.id} before parsing.")
    return {row.page_number: row.text for row in rows}


def verify_source(session: Session, source: Source) -> None:
    record = session.execute(
        select(Document.sha256, Document.status).where(Document.id == source.id).with_for_update()
    ).one_or_none()
    if record != (source.sha256, "extracted"):
        raise SourceParseError(f"Document {source.id} changed while parsing.")
