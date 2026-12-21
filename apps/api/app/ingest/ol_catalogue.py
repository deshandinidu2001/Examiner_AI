"""Register the core O/L subjects and queue locally reviewed source PDFs."""

import argparse
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, TypeAdapter, model_validator
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.admin_uploads import register_pdf
from app.ingest.extract import Source, extract_document
from app.ingest.ocr import Tesseract
from app.models import Document, Subject

CORE_SUBJECTS = {
    "buddhism-education": ("Buddhism", "බුද්ධ ධර්මය"),
    "english": ("English Language", "ඉංග්‍රීසි භාෂාව"),
    "history": ("History", "ඉතිහාසය"),
    "mathematics": ("Mathematics", "ගණිතය"),
    "science": ("Science", "විද්‍යාව"),
    "sinhala": ("Sinhala Language and Literature", "සිංහල භාෂාව හා සාහිත්‍යය"),
}


class LocalMaterial(BaseModel):
    subject: Literal[
        "buddhism-education", "english", "history", "mathematics", "science", "sinhala"
    ]
    kind: Literal["paper", "scheme", "textbook"]
    path: Path
    year: int | None = None
    grade: Literal[10, 11] | None = None

    @model_validator(mode="after")
    def check_period(self):
        if self.kind == "textbook":
            if self.grade is None or self.year is not None:
                raise ValueError("A textbook needs a grade.")
        elif self.year not in range(2021, 2026) or self.grade is not None:
            raise ValueError("A paper or scheme needs an exam year from 2021 to 2025.")
        return self


def register_subjects(db: Session) -> dict[str, Subject]:
    db.execute(
        insert(Subject)
        .values(
            [
                dict(slug=slug, name_en=names[0], name_si=names[1])
                for slug, names in CORE_SUBJECTS.items()
            ]
        )
        .on_conflict_do_nothing(index_elements=[Subject.slug])
    )
    return {
        row.slug: row for row in db.scalars(select(Subject).where(Subject.slug.in_(CORE_SUBJECTS)))
    }


def register_material(
    db: Session, root: Path, subjects: dict[str, Subject], material: LocalMaterial
):
    path = (root / material.path).resolve()
    if not path.is_relative_to(root / "data" / "ol-sources") or path.suffix.lower() != ".pdf":
        raise ValueError("Reviewed PDFs must be under data/ol-sources.")
    subject = subjects[material.subject]
    existing = db.scalars(
        select(Document)
        .where(
            Document.subject_id == subject.id,
            Document.type == material.kind,
            Document.year == material.year,
            Document.status != "needs_review",
        )
        .order_by(Document.id)
    )
    for document in existing:
        if not (root / document.path).is_file():
            continue
        if material.grade is None or f"Grade {material.grade} " in Path(document.path).stem:
            document.library_ready = material.kind != "scheme"
            return document
    label = f"Grade {material.grade}" if material.grade else str(material.year)
    doc = register_pdf(
        db,
        root,
        subject,
        material.kind,
        material.year,
        f"{label} {subject.name_en} {material.kind}.pdf",
        path.read_bytes(),
    )
    doc.library_ready = material.kind != "scheme"
    doc.language = "en" if material.subject == "english" else "si"
    return doc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, nargs="?")
    parser.add_argument("--extract", action="store_true")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    entries = (
        TypeAdapter(list[LocalMaterial]).validate_json(args.manifest.read_bytes())
        if args.manifest
        else []
    )
    engine = create_engine(DatabaseSettings().url())
    with Session(engine) as db, db.begin():
        subjects = register_subjects(db)
        sources = {}
        for entry in entries:
            document = register_material(db, root, subjects, entry)
            print(
                entry.subject, entry.year or entry.grade, entry.kind, document.id, document.status
            )
            if document.status != "extracted":
                sources[document.id] = Source(
                    document.id, entry.subject, document.path, document.sha256
                )
    if args.extract:
        ocr = Tesseract("tesseract")
        for source in sources.values():
            result = extract_document(root, engine, source, ocr, workers=4)
            print(
                source.id,
                result.total,
                result.error or result.failed_pages or "extracted",
                flush=True,
            )


if __name__ == "__main__":
    main()
