"""Rebuild verified chapters locally. Optional provider drafts stay in data."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import pymupdf
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.blocks import image_region, paragraphs
from app.ingest.studio_ai import generate
from app.models import Document, DocumentPage, Lesson, Subject
from app.routers.auth import textbook_file
from app.schemas.learning import LessonContent
from app.services.learning import published_lessons


def draft_path(row):
    return Path("data/studio") / f"{row.id}-{row.source_sha256}.json"


def prepare(db, row):
    book = db.get(Document, row.document_id)
    pages = row.content.get("reading_pages") or [r["pdf_page"] for r in row.content["references"]]
    path = textbook_file(Path.cwd().resolve(), db.get(Subject, book.subject_id).slug, book.path)
    if sha256(path.read_bytes()).hexdigest() != book.sha256:
        raise ValueError("Stale document")
    text = dict(
        db.execute(
            select(DocumentPage.page_number, DocumentPage.text).where(
                DocumentPage.document_id == book.id,
                DocumentPage.source_sha256 == book.sha256,
                DocumentPage.page_number.in_(pages),
            )
        ).all()
    )
    blocks = []
    with pymupdf.open(path) as pdf:
        for page in pages:
            lines = paragraphs(text[page])
            region = image_region(pdf[page - 1])
            if not lines and not region:
                continue
            title = next(
                (s for s in lines[:5] if 8 < len(s) < 56 and not s.endswith(".")), row.title
            )
            blocks.append(
                dict(
                    page=page,
                    title=title,
                    paragraphs=lines,
                    figure=dict(pdf_page=page, label=title, region=region) if region else None,
                )
            )
    return LessonContent.model_validate(
        {**row.content, "blocks": blocks, "version": 2}
    ).model_dump()


def build(engine, key, ai):
    with Session(engine) as db:
        row = db.scalar(published_lessons().where(Lesson.id == key).with_for_update(of=Lesson))
        if not row:
            return
        if row.content.get("version", 1) < 2 and row.content.get("reading_pages"):
            row.content = prepare(db, row)
        path = draft_path(row)
        title = row.title
        source = {b["page"]: " ".join(b["paragraphs"]) for b in row.content.get("blocks", [])}
        if not source:
            source = {
                row.content["references"][0]["pdf_page"]: str(
                    row.content["sections"] + row.content["examples"]
                )
            }
        db.commit()
    if ai and not path.exists():
        result = generate(
            {k: v[: max(550, 13500 // len(source))] for k, v in source.items()}, title
        )
        path.parent.mkdir(exist_ok=True, parents=True)
        path.with_suffix(".tmp").write_text(result.model_dump_json(), encoding="utf8")
        path.with_suffix(".tmp").replace(path)
        print(key, len(result.questions), len(result.topics), flush=True)


def main():
    parser = ArgumentParser()
    parser.add_argument("--ai", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    engine = create_engine(DatabaseSettings().url())
    with Session(engine) as db:
        ids = list(db.scalars(published_lessons().with_only_columns(Lesson.id)))[: args.limit]
    print(len(ids), "lessons")
    with ThreadPoolExecutor(3 if args.ai else 1) as pool:
        list(pool.map(lambda key: build(engine, key, args.ai), ids))


if __name__ == "__main__":
    main()
