from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from app.ingest.topics import chapter_slug
from app.models import Document, TextbookChunk, Topic


def topic_chapters(
    database: Connection | Session, topic_id: int, subject_id: int | None = None
) -> list[tuple[int, str]]:
    query = select(Topic.subject_id, Topic.slug).where(Topic.id == topic_id)
    if subject_id:
        query = query.where(Topic.subject_id == subject_id)
    topic = database.execute(query).one_or_none()
    if topic is None:
        return []
    pairs = database.execute(
        select(TextbookChunk.document_id, TextbookChunk.chapter)
        .join_from(TextbookChunk, Document)
        .where(Document.subject_id == topic.subject_id, TextbookChunk.chapter.is_not(None))
        .distinct()
    )
    return [
        (document, chapter)
        for document, chapter in pairs
        if chapter_slug(document, chapter) == topic.slug
    ]
