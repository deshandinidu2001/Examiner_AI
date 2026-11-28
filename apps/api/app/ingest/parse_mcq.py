import argparse
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import ValidationError
from sqlalchemy import Connection, Engine, create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.ingest.inventory import write_if_changed
from app.ingest.mcq import (
    ParsedQuestion,
    QuestionBlock,
    grounded_question,
    parse_question,
    question_blocks,
    read_answer_key,
)
from app.ingest.mcq_corrections import Corrections, PaperCorrection, load_corrections
from app.ingest.mcq_llm import McqLLM, McqModelError, OllamaMcqLLM
from app.ingest.page_text import score_text
from app.models import Document, DocumentPage, McqOption, Paper, Question, Subject


class McqParseError(Exception):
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


@dataclass(frozen=True, slots=True)
class ReadyQuestion:
    number: int
    page: int
    parsed: ParsedQuestion
    raw_text: str
    correct: int
    confidence: float


@dataclass(frozen=True, slots=True)
class PaperPlan:
    source: Source
    scheme: Source
    correction: PaperCorrection
    questions: dict[int, ReadyQuestion]

    @property
    def status(self) -> str:
        return "ready" if len(self.questions) == self.correction.expected_questions else "partial"


def pair_sources(
    sources: Sequence[Source], corrections: Corrections
) -> list[tuple[Source, Source]]:
    by_id = {source.id: source for source in sources}
    duplicates = Counter((source.subject_id, source.type, source.sha256) for source in sources)
    schemes: dict[tuple[int, int], list[Source]] = defaultdict(list)
    for source in sources:
        if source.type == "scheme":
            schemes[source.subject_id, source.year].append(source)

    papers = [source for source in sources if source.type == "paper"]
    papers.sort(
        key=lambda source: (source.subject, source.id not in corrections.papers, -source.year)
    )
    pairs = []
    counts: Counter[int] = Counter()
    for paper in papers:
        if counts[paper.subject_id] == 3:
            continue
        correction = corrections.papers.get(paper.id)
        scheme_id = correction.scheme_document_id if correction else None
        if scheme_id:
            scheme = by_id.get(scheme_id)
            if scheme is None or (scheme.subject_id, scheme.year, scheme.type) != (
                paper.subject_id,
                paper.year,
                "scheme",
            ):
                raise McqParseError(f"Paper document {paper.id} has an invalid scheme override.")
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
        raise McqParseError(f"Complete page extraction for document {source.id} before parsing.")
    return {row.page_number: row.text for row in rows}


def select_question_pages(pages: Mapping[int, str], correction: PaperCorrection) -> dict[int, str]:
    if correction.question_pages:
        if not set(correction.question_pages) <= pages.keys():
            raise McqParseError("A configured question page is missing.")
        return {number: pages[number] for number in correction.question_pages}
    # These sources combine Part I (MCQ) and Part II (essay). Explicit corrections can
    # supply the page range when the first four pages are not the MCQ section.
    return dict(sorted(pages.items())[:4])


def load_parsed_question(
    number: int,
    blocks: Sequence[QuestionBlock],
    pages: Mapping[int, str],
    correction: PaperCorrection,
    model: McqLLM | None,
) -> tuple[ParsedQuestion, int, str, float] | None:
    override = correction.questions.get(number)
    if override is not None:
        page = override.source_pdf_page
        if page not in pages:
            raise McqParseError(f"Corrected question {number} points to a missing PDF page.")
        raw = next((block.raw_text for block in blocks if block.page == page), pages[page])
        return override, page, raw, 1.0

    exact = []
    for block in blocks:
        if item := parse_question(block.body, correction.option_count):
            exact.append((item, block.page, block.raw_text, 0.9))
    if len(exact) == 1:
        return exact[0]
    if not exact and model is not None and len(blocks) == 1:
        block = blocks[0]
        item = model.parse(block.body, correction.option_count)
        if item is not None and grounded_question(item, block.body, correction.option_count):
            return item, block.page, block.raw_text, 0.65
    return None


def plan_paper(
    source: Source,
    scheme: Source,
    paper_pages: Mapping[int, str],
    scheme_pages: Mapping[int, str],
    correction: PaperCorrection,
    model: McqLLM | None,
) -> PaperPlan:
    selected_scheme = list(scheme_pages.values())
    if correction.scheme_pdf_page:
        if correction.scheme_pdf_page not in scheme_pages:
            raise McqParseError(f"Scheme document {scheme.id} is missing its configured key page.")
        selected_scheme = [scheme_pages[correction.scheme_pdf_page]]
    answers = read_answer_key(selected_scheme, correction.expected_questions)
    answers.update(correction.answers)
    selected_pages = select_question_pages(paper_pages, correction)
    if not correction.page_transcripts.keys() <= selected_pages.keys():
        raise McqParseError(f"Paper document {source.id} has a transcript outside its MCQ pages.")
    selected_pages.update(correction.page_transcripts)
    all_pages = {**paper_pages, **selected_pages}
    blocks = question_blocks(selected_pages, correction.expected_questions, correction.option_count)
    questions = {}
    for number, position in sorted(answers.items()):
        if number in correction.withhold or position > correction.option_count:
            continue
        parsed = load_parsed_question(number, blocks.get(number, []), all_pages, correction, model)
        if parsed is not None:
            item, page, raw, confidence = parsed
            questions[number] = ReadyQuestion(number, page, item, raw, position, confidence)
    return PaperPlan(source, scheme, correction, questions)


def set_fields(record: object, values: Mapping[str, object]) -> None:
    for field, value in values.items():
        if getattr(record, field) != value:
            setattr(record, field, value)


def save_options(session: Session, question: Question, item: ReadyQuestion) -> None:
    saved = {
        option.position: option
        for option in session.scalars(select(McqOption).where(McqOption.question_id == question.id))
    }
    for position, option in saved.items():
        if option.is_correct and position != item.correct:
            option.is_correct = False
        if position > len(item.parsed.options):
            session.delete(option)
    session.flush()
    for position, choice in enumerate(item.parsed.options, 1):
        values = {
            "label": choice.label,
            "text": choice.text,
            "is_correct": position == item.correct,
        }
        if position in saved:
            set_fields(saved[position], values)
        else:
            session.add(McqOption(question_id=question.id, position=position, **values))


def save_paper(session: Session, plan: PaperPlan) -> dict[int, int]:
    paper = session.scalars(
        select(Paper).where(Paper.document_id == plan.source.id, Paper.type == "mcq")
    ).one_or_none()
    if paper is None and not plan.questions:
        return {}
    if paper is not None and paper.parse_status is None:
        raise McqParseError(f"Paper {paper.id} is not owned by the MCQ importer.")
    fields = {
        "scheme_document_id": plan.scheme.id,
        "subject_id": plan.source.subject_id,
        "year": plan.source.year,
        "duration_minutes": plan.correction.duration_minutes,
        "total_marks": Decimal(plan.correction.expected_questions),
        "expected_question_count": plan.correction.expected_questions,
        "parse_status": plan.status,
    }
    if paper is None:
        paper = Paper(document_id=plan.source.id, type="mcq", **fields)
        session.add(paper)
        session.flush()
    else:
        set_fields(paper, fields)

    existing = {
        row.number: row
        for row in session.scalars(
            select(Question).where(
                Question.paper_id == paper.id, Question.type == "mcq", Question.part == ""
            )
        )
    }
    for number, row in existing.items():
        if row.parse_confidence is None:
            raise McqParseError(f"Question {row.id} is not owned by the MCQ importer.")
        if number not in plan.questions:
            session.delete(row)
    ids = {}
    for number, item in plan.questions.items():
        language = (
            score_text(item.parsed.stem, "embedded").language or plan.source.language or "mixed"
        )
        values = {
            "text": item.parsed.stem,
            "language": language,
            "raw_text": item.raw_text,
            "parse_confidence": item.confidence,
            "source_pdf_page": item.page,
        }
        question = existing.get(number)
        if question is None:
            question = Question(
                paper_id=paper.id,
                subject_id=plan.source.subject_id,
                number=number,
                part="",
                type="mcq",
                marks=Decimal("1"),
                **values,
            )
            session.add(question)
            session.flush()
        else:
            set_fields(question, values)
        save_options(session, question, item)
        ids[number] = question.id
    return ids


def review_report(plans: Sequence[PaperPlan], saved: Mapping[int, Mapping[int, int]]) -> str:
    lines = [
        "# MCQ parse review",
        "",
        "Confidence reflects the parse method. Local review is 1.00, regex is 0.90, and "
        "source-checked model output is 0.65. A dash marks an item held for review.",
        "",
    ]
    for plan in plans:
        lines.extend(
            [
                f"## Paper document {plan.source.id} and scheme document {plan.scheme.id}",
                "",
                f"{len(plan.questions)} of {plan.correction.expected_questions} questions saved "
                f"with one keyed option. Status **{plan.status}**.",
                "",
                "| Question number | Database ID | Confidence |",
                "| ---: | ---: | ---: |",
            ]
        )
        for number in range(1, plan.correction.expected_questions + 1):
            question = plan.questions.get(number)
            identifier = saved.get(plan.source.id, {}).get(number, "—")
            confidence = f"{question.confidence:.2f}" if question else "—"
            lines.append(f"| {number} | {identifier} | {confidence} |")
        lines.append("")
    return "\n".join(lines)


def build_mcqs(root: Path, engine: Engine, model: McqLLM | None) -> list[PaperPlan]:
    corrections = load_corrections(root / "data" / "corrections.yaml")
    lock = func.hashtext("examiner_ai.pdf_extraction")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        if not connection.scalar(select(func.pg_try_advisory_lock(lock))):
            raise McqParseError("Another extraction or parsing run is active.")
        try:
            sources = [
                Source(*row)
                for row in connection.execute(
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
            ]
            pairs = pair_sources(sources, corrections)
            if not pairs:
                raise McqParseError("Extract matched paper and scheme documents before parsing.")
            plans = []
            for paper, scheme in pairs:
                plan = plan_paper(
                    paper,
                    scheme,
                    document_pages(connection, paper),
                    document_pages(connection, scheme),
                    corrections.papers.get(paper.id, PaperCorrection()),
                    model,
                )
                plans.append(plan)
                print(
                    f"Document {paper.id} matched scheme {scheme.id}. "
                    f"{len(plan.questions)}/{plan.correction.expected_questions} keyed questions.",
                    flush=True,
                )
            saved = {}
            with Session(engine) as session, session.begin():
                for plan in plans:
                    for source in (plan.source, plan.scheme):
                        checksum = session.scalar(
                            select(Document.sha256)
                            .where(Document.id == source.id)
                            .with_for_update()
                        )
                        if checksum != source.sha256:
                            raise McqParseError(f"Document {source.id} changed while parsing.")
                    saved[plan.source.id] = save_paper(session, plan)
            for subject in sorted({plan.source.subject for plan in plans}):
                report = review_report(
                    [plan for plan in plans if plan.source.subject == subject], saved
                )
                write_if_changed(root / "docs" / f"parse-review-mcq-{subject}.md", report)
            return plans
        finally:
            connection.execute(select(func.pg_advisory_unlock(lock)))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Parse MCQ questions and match marking-scheme keys."
    )
    parser.add_argument("--llm-model", help="Use this local Ollama model for secondary parsing.")
    args = parser.parse_args()
    try:
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        try:
            model = OllamaMcqLLM(args.llm_model) if args.llm_model else None
            plans = build_mcqs(Path.cwd(), engine, model)
        finally:
            engine.dispose()
    except (McqParseError, McqModelError, OSError) as exc:
        print(f"MCQ parsing failed. {exc}", file=sys.stderr)
        return 1
    except (ValidationError, yaml.YAMLError):
        print("MCQ parsing rejected the local settings or corrections YAML.", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("MCQ parsing could not use PostgreSQL. Check Compose and Alembic.", file=sys.stderr)
        return 1
    ready = sum(plan.status == "ready" for plan in plans)
    question_count = sum(len(plan.questions) for plan in plans)
    print(
        f"Saved {question_count} keyed questions across {len(plans)} sources. "
        f"{ready} complete papers."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
