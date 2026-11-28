import argparse
import json
import os
import sys
from collections.abc import Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from statistics import mean

import pymupdf
from pydantic import ValidationError
from sqlalchemy import Engine, create_engine, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.config import DatabaseSettings
from app.ingest.inventory import display_path, write_if_changed
from app.ingest.ocr import OCR_DPI, OcrEngine, OcrError, Tesseract
from app.ingest.page_text import QUALITY_THRESHOLD, PageText, embedded_text, ocr_page
from app.models import Document, DocumentPage, Subject

ADAPTIVE_RETRY_THRESHOLD = 0.45


class ExtractionError(Exception):
    """Extraction could not continue for this source."""


@dataclass(frozen=True, slots=True)
class Source:
    id: int
    subject: str
    path: str
    sha256: str


@dataclass(frozen=True, slots=True)
class DocumentQuality:
    path: str
    subject: str
    total: int
    cached: int
    embedded: int
    ocr: int
    average: float | None
    low_pages: tuple[int, ...] = ()
    failed_pages: tuple[int, ...] = ()
    error: str | None = None


def read_source(root: Path, source: Source) -> bytes:
    path = (root / source.path).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ExtractionError("Source path lies outside the repository.")
    data = path.read_bytes()
    if sha256(data).hexdigest() != source.sha256:
        raise ExtractionError("Source checksum changed. Run inventory again.")
    return data


def cached_pages(engine: Engine, source: Source, profile: str) -> dict[int, PageText]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                DocumentPage.page_number,
                DocumentPage.text,
                DocumentPage.method,
                DocumentPage.language,
                DocumentPage.quality_score,
            ).where(
                DocumentPage.document_id == source.id,
                DocumentPage.source_sha256 == source.sha256,
                DocumentPage.extraction_profile == profile,
            )
        )
        return {
            number: PageText(text, method, language, quality)
            for number, text, method, language, quality in rows
        }


def save_page(engine: Engine, source: Source, profile: str, number: int, result: PageText) -> None:
    values = {
        "source_sha256": source.sha256,
        "extraction_profile": profile,
        **asdict(result),
    }
    statement = insert(DocumentPage).values(document_id=source.id, page_number=number, **values)
    with engine.begin() as connection:
        current_sha = connection.scalar(
            select(Document.sha256).where(Document.id == source.id).with_for_update()
        )
        if current_sha != source.sha256:
            raise ExtractionError("Document registry changed during extraction.")
        connection.execute(
            statement.on_conflict_do_update(
                index_elements=[DocumentPage.document_id, DocumentPage.page_number],
                set_={key: statement.excluded[key] for key in values},
            )
        )


def recognize_page(ocr: OcrEngine, image: bytes) -> PageText:
    result = ocr_page(ocr.recognize(image))
    if result.quality_score >= ADAPTIVE_RETRY_THRESHOLD:
        return result
    try:
        alternative = ocr_page(ocr.recognize(image, adaptive=True))
    except OcrError:
        return result
    return max(result, alternative, key=lambda page: page.quality_score)


def collect_completed(
    pending: dict[Future[PageText], int],
) -> list[tuple[int, PageText | None]]:
    completed, _ = wait(pending, return_when=FIRST_COMPLETED)
    results = []
    for future in completed:
        number = pending.pop(future)
        try:
            results.append((number, future.result()))
        except OcrError:
            results.append((number, None))
    return results


def extract_pages(
    pdf: pymupdf.Document,
    engine: Engine,
    source: Source,
    ocr: OcrEngine,
    workers: int,
    pages: dict[int, PageText],
) -> None:
    pending: dict[Future[PageText], int] = {}

    def save_completed() -> None:
        for number, result in collect_completed(pending):
            if result is not None:
                save_page(engine, source, ocr.profile, number, result)
                pages[number] = result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for number in range(1, pdf.page_count + 1):
            if number in pages:
                continue
            try:
                page = pdf[number - 1]
                result = embedded_text(page)
                if result is None:
                    pixels = page.get_pixmap(
                        dpi=OCR_DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False
                    )
                    image = pixels.tobytes("pnm")
            except (RuntimeError, ValueError):
                continue
            if result is not None:
                save_page(engine, source, ocr.profile, number, result)
                pages[number] = result
            else:
                pending[pool.submit(recognize_page, ocr, image)] = number
                if len(pending) >= 2 * workers:
                    save_completed()
        while pending:
            save_completed()


def update_document_status(engine: Engine, source: Source, status: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            update(Document)
            .where(
                Document.id == source.id,
                Document.sha256 == source.sha256,
                Document.status.not_in(("needs_review", status)),
            )
            .values(status=status)
        )


def extract_document(
    root: Path, engine: Engine, source: Source, ocr: OcrEngine, workers: int
) -> DocumentQuality:
    try:
        data = read_source(root, source)
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass or not pdf.page_count:
                raise ExtractionError("PDF is locked or has no pages.")
            total = pdf.page_count
            pages = cached_pages(engine, source, ocr.profile)
            cached = len(pages)
            if cached < total:
                update_document_status(engine, source, "pending")
            extract_pages(pdf, engine, source, ocr, workers, pages)
    except ExtractionError as exc:
        return DocumentQuality(source.path, source.subject, 0, 0, 0, 0, None, error=str(exc))
    except (OSError, RuntimeError, ValueError):
        return DocumentQuality(
            source.path, source.subject, 0, 0, 0, 0, None, error="PDF could not be read."
        )

    ordered = [(number, pages[number]) for number in range(1, total + 1) if number in pages]
    missing = tuple(number for number in range(1, total + 1) if number not in pages)
    update_document_status(engine, source, "failed" if missing else "extracted")
    if not missing:
        payload = {
            "source": asdict(source),
            "extraction_profile": ocr.profile,
            "pages": [{"page_number": number, **asdict(result)} for number, result in ordered],
        }
        write_if_changed(
            root / "data" / "extracted" / str(source.id) / f"{source.sha256}.json",
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        )
    ocr_count = sum(result.method == "ocr" for _, result in ordered)
    return DocumentQuality(
        path=source.path,
        subject=source.subject,
        total=total,
        cached=cached,
        embedded=len(ordered) - ocr_count,
        ocr=ocr_count,
        average=mean(result.quality_score for _, result in ordered) if ordered else None,
        low_pages=tuple(
            number for number, result in ordered if result.quality_score < QUALITY_THRESHOLD
        ),
        failed_pages=missing,
    )


def page_ranges(pages: Sequence[int]) -> str:
    ranges: list[list[int]] = []
    for number in pages:
        if ranges and number == ranges[-1][-1] + 1:
            ranges[-1].append(number)
        else:
            ranges.append([number])
    return (
        ", ".join(
            str(group[0]) if len(group) == 1 else f"{group[0]}–{group[-1]}" for group in ranges
        )
        or "—"
    )


def quality_report(results: Sequence[DocumentQuality], profile: str) -> str:
    lines = [
        "# Page extraction quality",
        "",
        f"Extraction profile `{profile}`.",
        "",
        "Scores range from 0 to 1 and summarize supported characters, text volume, and "
        "Tesseract word confidence for OCR output. Character accuracy requires labelled pages.",
        f"Initial OCR scores below {ADAPTIVE_RETRY_THRESHOLD:.2f} use adaptive thresholding. "
        "The result with the higher score is retained.",
        f"Pages below {QUALITY_THRESHOLD:.2f} are listed using 1-based PDF page numbers.",
        "",
        "| Document | Pages | Embedded | OCR | Mean score | Low-quality pages | Missing pages |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for item in results:
        average = f"{item.average:.3f}" if item.average is not None else "—"
        missing = item.error or page_ranges(item.failed_pages)
        lines.append(
            f"| {display_path(item.path)} | {item.total} | {item.embedded} | {item.ocr} | "
            f"{average} | {page_ranges(item.low_pages)} | {missing} |"
        )
    lines.extend(
        [
            "",
            f"Processed {sum(item.embedded + item.ocr for item in results):,} pages across "
            f"{len(results)} files. {sum(len(item.low_pages) for item in results):,} pages fell "
            "below the quality threshold.",
        ]
    )
    return "\n".join(lines) + "\n"


def extract_sources(
    root: Path, engine: Engine, ocr: OcrEngine, workers: int, sources: Sequence[Source]
) -> list[DocumentQuality]:
    if not sources:
        raise ExtractionError("Inventory the source PDFs before extraction.")
    results = []
    for source in sources:
        print(f"Extracting {source.path}", flush=True)
        result = extract_document(root, engine, source, ocr, workers)
        results.append(result)
        average = f"{result.average:.3f}" if result.average is not None else "unavailable"
        print(
            f"  Pages {result.embedded + result.ocr}/{result.total}, embedded {result.embedded}, "
            f"OCR {result.ocr}, cached {result.cached}, low-quality {len(result.low_pages)}. "
            f"Mean quality {average}.",
            flush=True,
        )
    write_if_changed(root / "docs" / "extraction-quality.md", quality_report(results, ocr.profile))
    return results


def extract(root: Path, engine: Engine, ocr: OcrEngine, workers: int) -> list[DocumentQuality]:
    lock = func.hashtext("examiner_ai.pdf_extraction")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        if not connection.scalar(select(func.pg_try_advisory_lock(lock))):
            raise ExtractionError("An extraction run is already active in this database.")
        try:
            sources = [
                Source(*row)
                for row in connection.execute(
                    select(Document.id, Subject.slug, Document.path, Document.sha256)
                    .join_from(Document, Subject)
                    .order_by(Subject.slug, Document.path)
                )
                if Path(row.path).suffix.casefold() == ".pdf"
            ]
            return extract_sources(root, engine, ocr, workers, sources)
        finally:
            connection.execute(select(func.pg_advisory_unlock(lock)))


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract registered PDF pages with OCR fallback.")
    parser.add_argument("--tesseract", default="tesseract", help="Tesseract executable or path.")
    parser.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 1))
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive.")
    try:
        ocr = Tesseract(args.tesseract)
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        try:
            results = extract(Path.cwd(), engine, ocr, args.workers)
        finally:
            engine.dispose()
    except (ExtractionError, OcrError, OSError, ValidationError) as exc:
        print(f"Extraction failed. {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Extraction could not use PostgreSQL. Check Compose and Alembic.", file=sys.stderr)
        return 1
    print("See docs/extraction-quality.md.", flush=True)
    return int(any(item.failed_pages or item.error for item in results))


if __name__ == "__main__":
    raise SystemExit(main())
