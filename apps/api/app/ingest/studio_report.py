"""Export local lesson readiness without disclosing source text."""

import csv
from argparse import ArgumentParser
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.studio_build import draft_path
from app.models import Document, Subject
from app.services.learning import published_lessons, quick_check_questions


def measure(db, row):
    slug = db.get(Subject, db.get(Document, row.document_id).subject_id).slug
    items = quick_check_questions(db, row)
    count = sum(i.type == "mcq" for i in items)
    content = row.content
    blocks = content.get("blocks", [])
    sections = content["sections"]
    lines = set(content.get("key_theory", []))
    for part in sections + blocks:
        lines.update(part["paragraphs"])
    return dict(
        subject=slug,
        grade=row.grade,
        chapter=row.chapter,
        id=row.id,
        mcqs=count,
        missing=max(0, 10 - count),
        written=len(items) - count,
        flashcards=min(32, sum(len(p) > 30 for p in lines)),
        figures=sum(bool(b.get("figure")) for b in blocks + sections + content["examples"]),
        blocks=len(blocks),
        examples=len(content["examples"]),
        draft=draft_path(row).exists(),
    )


def main():
    parser = ArgumentParser()
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    with Session(create_engine(DatabaseSettings().url())) as db:
        rows = [measure(db, row) for row in db.scalars(published_lessons())]
    if not rows:
        raise SystemExit("No published lessons")
    path = Path("data/studio-coverage.csv")
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(path, len(rows), sum(r["missing"] > 0 for r in rows), "below target")
    for k in list(rows[0])[4:]:
        print(k, sum(r[k] for r in rows), sum(bool(r[k]) for r in rows))

    if args.strict and any(row["missing"] or not row["written"] for row in rows):
        raise SystemExit("Unfinished question banks. See data/studio-coverage.csv")


if __name__ == "__main__":
    main()
