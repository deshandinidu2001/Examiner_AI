import argparse
import json
from hashlib import sha256
from html import escape
from pathlib import Path

import pymupdf
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ingest.topics import chapter_slug
from app.models import (
    Document,
    McqOption,
    Paper,
    Question,
    RubricPoint,
    Subject,
    TextbookChunk,
    Topic,
)
from app.services.auth import auth_engine
from app.services.demo import DEMO_PDF, SLUG

FIXTURE = Path(__file__).with_name("water.json")
FONT = Path("/usr/share/fonts/truetype/noto/NotoSansSinhala-Regular.ttf")


def render(fixture: dict, font: Path, target: Path = DEMO_PDF) -> None:
    if not font.is_file():
        raise FileNotFoundError("Provide a Sinhala TrueType font with --font.")
    archive = pymupdf.Archive(str(font.parent))
    css = (
        f'@font-face {{ font-family: Sinhala; src: url("{font.name}"); }}'
        "body { font-family: Sinhala, sans-serif; font-size: 15pt; line-height: 1.6; }"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        for item in fixture["pages"]:
            page = doc.new_page(width=595, height=420)
            body = f'<h1>{escape(item["title"])}</h1><p>{escape(item["passage"])}</p>'
            spare, _ = page.insert_htmlbox((52, 50, 543, 370), body, css=css, archive=archive)
            if spare < 0:
                raise ValueError("Demo text does not fit in the PDF.")
        target.write_bytes(doc.tobytes(garbage=3, deflate=True, no_new_id=True))


def initialize(fixture: dict) -> int:
    pdf_hash = sha256(DEMO_PDF.read_bytes()).hexdigest()
    fixture_hash = sha256(FIXTURE.read_bytes()).hexdigest()
    with Session(auth_engine()) as db, db.begin():
        db.execute(select(func.pg_advisory_xact_lock(312846522)))
        subject = db.scalar(
            insert(Subject).values(
                slug=SLUG, name_en="Demo · School garden", name_si="ආදර්ශ පාසල් වත්ත",
            )
            .on_conflict_do_update(index_elements=[Subject.slug], set_={"slug": SLUG})
            .returning(Subject)
        )
        book = db.scalar(select(Document).where(Document.path == DEMO_PDF.as_posix()))
        if book:
            if book.subject_id != subject.id:
                raise ValueError("The demo PDF path already belongs to another subject.")
            book.sha256 = pdf_hash
            chunks = select(TextbookChunk).where(TextbookChunk.document_id == book.id)
            for chunk in db.scalars(chunks):
                chunk.source_sha256 = pdf_hash
            return subject.id
        book = Document(
            subject_id=subject.id, type="textbook", path=DEMO_PDF.as_posix(),
            status="extracted", language="mixed", sha256=pdf_hash,
        )
        db.add(book)
        db.flush()
        topic = Topic(
            subject_id=subject.id, slug=chapter_slug(book.id, "Rainwater"),
            name="Rainwater · වැසි ජලය", language="mixed",
        )
        db.add(topic)
        db.flush()
        for index, item in enumerate(fixture["pages"], 1):
            db.add(TextbookChunk(
                document_id=book.id, book=fixture["book"], chapter="Rainwater", pdf_page=index,
                position=1, printed_page=str(index), text=item["passage"],
                language=item["language"], source_sha256=pdf_hash,
                extraction_profile="original-demo",
            ))
        for mode in ("mcq", "essay"):
            source, scheme = [
                Document(
                    subject_id=subject.id, type=kind, status="extracted", language="mixed",
                    year=2026, path=f"sample_data/water.json#{mode}-{kind}", sha256=fixture_hash,
                )
                for kind in ("paper", "scheme")
            ]
            db.add_all([source, scheme])
            db.flush()
            count = len(fixture["pages"])
            paper = Paper(
                subject_id=subject.id, document_id=source.id, scheme_document_id=scheme.id,
                year=2026, type=mode, duration_minutes=5,
                total_marks=count * (1 if mode == "mcq" else 2),
                parse_status="ready", expected_question_count=count,
            )
            db.add(paper)
            db.flush()
            for number, item in enumerate(fixture["pages"], 1):
                add_question(db, paper, topic.id, mode, item, number)
        return subject.id


def add_question(db: Session, paper: Paper, topic: int, mode: str, item: dict, number: int) -> None:
    question = Question(
        paper_id=paper.id, subject_id=paper.subject_id, topic_id=topic, number=number,
        type=mode, language=item["language"], text=item[mode], marks=1 if mode == "mcq" else 2,
        source="past_paper", model_answer=" ".join(item["rubric"]) if mode == "essay" else None,
    )
    db.add(question)
    db.flush()
    if mode == "mcq":
        db.add_all([
            McqOption(
                question_id=question.id, position=pos, label=str(pos), text=text,
                is_correct=pos == 1,
            )
            for pos, text in enumerate(item["options"], 1)
        ])
    else:
        db.add_all([
            RubricPoint(question_id=question.id, position=pos, text=text, marks=1)
            for pos, text in enumerate(item["rubric"], 1)
        ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Render and seed the original bilingual demo.")
    parser.add_argument("--font", type=Path, default=FONT)
    parser.add_argument("--render-only", action="store_true")
    args = parser.parse_args()
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if args.render_only or not DEMO_PDF.is_file():
        render(fixture, args.font)
    if not args.render_only:
        print(f"Demo subject ready, ID {initialize(fixture)}.")


if __name__ == "__main__":
    main()
