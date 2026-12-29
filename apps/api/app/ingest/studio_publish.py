"""Attach independently checked items. Run with --apply after reviewing drafts."""

from argparse import ArgumentParser
from difflib import SequenceMatcher

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.studio_ai import Draft, lesson_language
from app.ingest.studio_build import draft_path
from app.models import Lesson, LessonQuestion, McqOption, Question, RubricPoint, TextbookChunk
from app.schemas.learning import LessonContent
from app.services.learning import lesson_questions, published_lessons


def install(db, row):
    path = draft_path(row)
    if not path.exists():
        return
    draft = Draft.model_validate_json(path.read_text(encoding="utf8"))
    chunks = dict(
        db.execute(
            select(TextbookChunk.pdf_page, TextbookChunk.id)
            .where(
                TextbookChunk.document_id == row.document_id,
                TextbookChunk.source_sha256 == row.source_sha256,
            )
            .order_by(TextbookChunk.position.desc())
        ).all()
    )
    source = db.get(TextbookChunk, next(iter(chunks.values())))
    from app.models import Document

    subject = db.get(Document, source.document_id).subject_id
    current = lesson_questions(db, row.id, subject)
    seen = [q.text.lower() for q in current]
    language = lesson_language(row.title, row.language)
    count = sum(
        q.type == "mcq" and lesson_language(q.text or "", "mixed") == language for q in current
    )

    def create(stem, page, answer, kind):
        key = len(seen) + 1
        item = Question(
            subject_id=subject,
            number=key,
            language=language,
            type=kind,
            source="generated",
            source_pdf_page=page,
            reference_chunk_id=chunks[page],
            text=stem,
            model_answer=answer,
            marks=1,
        )
        db.add(item)
        db.flush()
        db.add(LessonQuestion(lesson_id=row.id, question_id=item.id, position=key))
        seen.append(stem.lower())
        return item.id

    for q in draft.questions:
        if count >= 10:
            break
        if (
            q.page not in chunks
            or not q.stem.strip()
            or not q.why.strip()
            or lesson_language(q.stem, "mixed") != language
            or any(not choice.strip() for choice in q.options)
            or q.page
            not in (
                {b["page"] for b in row.content.get("blocks", [])}
                or {row.content["references"][0]["pdf_page"]}
            )
            or not 0 <= q.answer < 4
            or len(q.options) != 4
            or len(set(v.casefold().strip() for v in q.options)) != 4
            or any(SequenceMatcher(None, s, q.stem.lower()).ratio() > 0.84 for s in seen)
        ):
            continue
        key = create(q.stem, q.page, q.why, "mcq")
        for i, opt in enumerate(q.options):
            db.add(
                McqOption(
                    question_id=key,
                    position=i + 1,
                    label=str(i + 1),
                    text=opt,
                    is_correct=i == q.answer,
                )
            )
        count += 1
    page = row.content["references"][0]["pdf_page"]
    if (
        sum(q.type != "mcq" and lesson_language(q.text or "", "mixed") == language for q in current)
        < 2
        and draft.written
        and draft.solution
        and lesson_language(draft.written, "mixed") == language
        and draft.written.lower() not in seen
        and page in chunks
    ):
        key = create(draft.written, page, draft.solution, "structured")
        db.add(RubricPoint(question_id=key, position=1, marks=1, text=draft.solution))
    content = LessonContent.model_validate(row.content)
    for topic in draft.topics:
        for block in content.blocks:
            if (
                block.page == topic.page
                and topic.evidence in " ".join(block.paragraphs)
                and topic.explanation not in block.paragraphs
                and len(topic.title) <= 180
            ):
                block.title = topic.title
                block.paragraphs.insert(0, topic.explanation)
    row.content = LessonContent.model_validate(content.model_dump()).model_dump()
    print(row.id, count)


def main():
    parser = ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--lesson", type=int, action="append")
    opts = parser.parse_args()
    with Session(create_engine(DatabaseSettings().url())) as db:
        query = published_lessons()
        if opts.lesson:
            query = query.where(Lesson.id.in_(opts.lesson))
        for row in db.scalars(query.with_for_update(of=Lesson)):
            install(db, row)
        db.flush()
        if opts.apply:
            db.commit()


if __name__ == "__main__":
    main()
