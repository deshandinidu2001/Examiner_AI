import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from hashlib import file_digest
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import ValidationError
from sqlalchemy import Connection, Engine, create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.config import DatabaseSettings
from app.ingest.classify import Classification, classify
from app.models import Document, Subject

ISSUE_LABELS = {
    "encrypted_pdf": "PDF requires a password",
    "insufficient_text": "Too little usable embedded text in the sample",
    "language_conflict": "Medium label and sampled script disagree",
    "legacy_fonts": "Legacy font detected",
    "multiple_paper_numbers": "Multiple paper numbers found",
    "multiple_years": "Multiple years found",
    "paper_number_conflict": "Paper numbers disagree",
    "type_conflict": "Path and sampled title suggest different types",
    "unknown_language": "Language unconfirmed",
    "unknown_paper_number": "Paper number unconfirmed",
    "unknown_type": "Document type unconfirmed",
    "unknown_year": "Exam year unconfirmed",
    "unreadable_pdf": "PDF could not be read",
    "unsupported_format": "File format needs review",
    "year_conflict": "Exam years disagree",
}
REVIEW_ISSUES = {
    "encrypted_pdf",
    "unreadable_pdf",
    "unsupported_format",
    "type_conflict",
    "year_conflict",
    "multiple_years",
    "language_conflict",
}


class InventoryError(Exception):
    """The inventory could not be completed."""


@dataclass(frozen=True, slots=True)
class InventoryEntry:
    subject: str
    path: str
    size_bytes: int
    sha256: str
    classification: Classification

    @property
    def status(self) -> str:
        if self.classification.type is None or REVIEW_ISSUES.intersection(
            self.classification.issues
        ):
            return "needs_review"
        return "pending"


def collect_inventory(root: Path, slugs: Iterable[str]) -> list[InventoryEntry]:
    root = root.resolve()
    registered = {slug.casefold(): slug for slug in slugs}
    folders: dict[str, Path] = {}
    for child in sorted(root.iterdir()):
        slug = registered.get(child.name.casefold())
        if slug is None or child.is_symlink() or not child.is_dir():
            continue
        if child.resolve().parent != root:
            continue
        if slug in folders:
            raise InventoryError(f"Multiple source folders match the subject {slug}.")
        folders[slug] = child

    if not folders:
        raise InventoryError(
            "No source folders match registered subjects in the current directory."
        )

    records = []
    for slug, folder in sorted(folders.items()):
        for path in sorted(folder.rglob("*")):
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(folder):
                continue
            relative = path.relative_to(root)
            before = path.stat()
            with path.open("rb") as source:
                digest = file_digest(source, "sha256").hexdigest()
            labels = classify(path, relative.parts)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise InventoryError(
                    f"Source changed during inventory. Retry after it settles: {relative}"
                )
            records.append(InventoryEntry(slug, relative.as_posix(), after.st_size, digest, labels))
    return records


def duplicates(records: Iterable[InventoryEntry]) -> list[list[InventoryEntry]]:
    groups: dict[str, list[InventoryEntry]] = defaultdict(list)
    for record in records:
        groups[record.sha256].append(record)
    return [group for group in groups.values() if len(group) > 1]


def render_manifest(records: Sequence[InventoryEntry]) -> str:
    payload = {
        "schema_version": 1,
        "documents": [
            {
                "path": record.path,
                "subject": record.subject,
                "size_bytes": record.size_bytes,
                "sha256": record.sha256,
                "status": record.status,
                **asdict(record.classification),
            }
            for record in records
        ],
        "duplicate_paths": [[record.path for record in group] for group in duplicates(records)],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def counts(records: Sequence[InventoryEntry]) -> tuple[Counter[str], Counter[str]]:
    types = Counter(record.classification.type or "unknown" for record in records)
    languages = Counter(record.classification.language or "unknown" for record in records)
    return types, languages


def grouped(records: Iterable[InventoryEntry]) -> dict[str, list[InventoryEntry]]:
    groups: dict[str, list[InventoryEntry]] = defaultdict(list)
    for record in records:
        groups[record.subject].append(record)
    return dict(sorted(groups.items()))


def display_path(path: str) -> str:
    safe = escape(path).replace("|", "&#124;").replace("\r", "\\r").replace("\n", "\\n")
    return f"<code>{safe}</code>"


def render_report(records: Sequence[InventoryEntry]) -> str:
    lines = [
        "# Data inventory",
        "",
        "This report lists source filenames and derived metadata. Language can be unconfirmed "
        "for scanned pages. Filename medium labels are used when present.",
        "",
        "## Counts",
        "",
        "| Subject | Files | Papers | Schemes | Textbooks | Unknown type |"
        " si | en | mixed | Unknown language |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for slug, items in [*grouped(records).items(), ("Total", records)]:
        types, languages = counts(items)
        values = (
            len(items),
            types["paper"],
            types["scheme"],
            types["textbook"],
            types["unknown"],
            languages["si"],
            languages["en"],
            languages["mixed"],
            languages["unknown"],
        )
        lines.append(f"| {escape(slug)} | " + " | ".join(map(str, values)) + " |")

    lines.extend(
        [
            "",
            "## Files",
            "",
            "| File | Type | Year | Paper no. | Language | PDF pages |",
            "| --- | --- | ---: | ---: | --- | ---: |",
        ]
    )
    for record in records:
        labels = record.classification
        values = (labels.type, labels.year, labels.paper_number, labels.language, labels.page_count)
        cells = " | ".join(str(value) if value is not None else "—" for value in values)
        lines.append(f"| {display_path(record.path)} | {cells} |")

    lines.extend(["", "## Files to review", ""])
    for record in records:
        if record.classification.issues:
            reasons = ". ".join(ISSUE_LABELS[issue] for issue in record.classification.issues)
            lines.append(f"- {display_path(record.path)} — {reasons}.")
    if not any(record.classification.issues for record in records):
        lines.append("No classification issues found.")

    lines.extend(["", "## Identical file contents", ""])
    groups = duplicates(records)
    for group in groups:
        paths = ", ".join(display_path(record.path) for record in group)
        years = {record.classification.year for record in group} - {None}
        note = " Verify the year labels." if len(years) > 1 else ""
        lines.append(f"- {paths} share the same SHA-256 checksum.{note}")
    if not groups:
        lines.append("No repeated checksums found.")
    return "\n".join(lines) + "\n"


def register_documents(
    connection: Connection, records: Sequence[InventoryEntry], subject_ids: Mapping[str, int]
) -> int:
    rows = [
        {
            "subject_id": subject_ids[record.subject],
            "path": record.path,
            "sha256": record.sha256,
            "type": record.classification.type,
            "year": record.classification.year,
            "language": record.classification.language,
            "status": record.status,
        }
        for record in records
    ]
    if not rows:
        return 0

    statement = insert(Document).values(rows)
    updates = {key: statement.excluded[key] for key in rows[0] if key != "path"}
    upsert = statement.on_conflict_do_update(
        index_elements=[Document.path],
        set_=updates,
        where=Document.sha256.is_distinct_from(statement.excluded.sha256),
    )
    return len(connection.scalars(upsert.returning(Document.id)).all())


def write_if_changed(path: Path, content: str) -> None:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
    try:
        temporary.write_text(content, encoding="utf-8", newline="\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def inventory(root: Path, engine: Engine) -> tuple[list[InventoryEntry], int]:
    with engine.connect() as connection:
        subject_ids = dict(connection.execute(select(Subject.slug, Subject.id)).tuples().all())
    records = collect_inventory(root, subject_ids)
    with engine.begin() as connection:
        changed = register_documents(connection, records, subject_ids)
    write_if_changed(root / "data/manifest.json", render_manifest(records))
    write_if_changed(root / "docs/data-inventory.md", render_report(records))
    return records, changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Inventory local subject files.")
    parser.parse_args()
    try:
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        try:
            records, changed = inventory(Path.cwd(), engine)
        finally:
            engine.dispose()
    except (InventoryError, OSError, ValidationError) as exc:
        print(f"Inventory failed. {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Inventory could not register documents. Check PostgreSQL and Alembic.", file=sys.stderr
        )
        return 1

    for slug, items in grouped(records).items():
        types, languages = counts(items)
        print(f"{slug}: {len(items)} files, types={dict(types)}, languages={dict(languages)}")
        for record in items:
            if record.classification.issues:
                print(f"  {record.path}: {', '.join(record.classification.issues)}")
    print(f"Registered or updated {changed} of {len(records)} paths.")
    print(f"Found {len(duplicates(records))} groups of identical files.")
    print("See docs/data-inventory.md and data/manifest.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
