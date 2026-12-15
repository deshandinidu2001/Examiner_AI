"""Resolve textbook chapters without overwriting reviewed syllabus tags."""

import re
from collections import defaultdict

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.topics import Chapter, chapter_slug, classify, terms
from app.models import Document, Question, TextbookChunk, Topic


class Contents(BaseModel):
    id: int
    document_id: int
    grade: int
    name: str
    chapter: str
    sections: list[str]
    years: dict[int, int] = {}


def book_grade(book: str) -> int | None:
    match = re.search(r"(?<!\d)(10|11)(?!\d)", book)
    return int(match[1]) if match else None


def chapters(session: Session, subject: int):
    rows = session.execute(
        select(
            TextbookChunk.id,
            TextbookChunk.document_id,
            TextbookChunk.book,
            TextbookChunk.chapter,
            TextbookChunk.section,
            TextbookChunk.text,
        )
        .join(Document)
        .where(
            Document.subject_id == subject,
            Document.type == "textbook",
            Document.status == "extracted",
            TextbookChunk.source_sha256 == Document.sha256,
            TextbookChunk.chapter.is_not(None),
        )
        .order_by(TextbookChunk.document_id, TextbookChunk.pdf_page, TextbookChunk.id)
    )
    names = {t.slug: t for t in session.scalars(select(Topic).where(Topic.subject_id == subject))}
    contents: dict[str, Contents] = {}
    vocabulary: dict[int, set[str]] = defaultdict(set)
    keywords: dict[int, set[str]] = defaultdict(set)
    chunks: dict[int, int] = {}
    mapped: dict[int, int] = {}
    for key, doc, book, chapter, section, body in rows:
        grade = book_grade(book)
        if not grade or not chapter.strip() or chapter.strip() == "0":
            continue
        slug = chapter_slug(doc, chapter)
        if slug not in contents:
            topic = names.get(slug)
            contents[slug] = Contents(
                id=key,
                document_id=doc,
                grade=grade,
                chapter=chapter,
                name=topic.name if topic else chapter,
                sections=[],
            )
            if topic:
                mapped[topic.id] = key
        item = contents[slug]
        chunks[key] = item.id
        vocabulary[item.id].update(terms(body))
        keywords[item.id].update(terms(chapter))
        if section and section != chapter and len(section) <= 100:
            keywords[item.id].update(terms(section))
            if section not in item.sections:
                item.sections.append(section)
    candidates = [
        Chapter(c.id, c.name, frozenset(keywords[c.id]), frozenset(vocabulary[c.id]))
        for c in contents.values()
    ]
    return list(contents.values()), candidates, chunks, mapped


def match_question(question: Question, candidates, chunks, mapped) -> int | None:
    if question.reference_chunk_id in chunks:
        return chunks[question.reference_chunk_id]
    if question.topic_id in mapped:
        return mapped[question.topic_id]
    return classify(question.text, candidates, None)[0]
