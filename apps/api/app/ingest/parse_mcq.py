import argparse
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import ValidationError
from sqlalchemy import Engine, create_engine, select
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
from app.ingest.mcq_corrections import PaperCorrection, load_corrections
from app.ingest.mcq_gemini import GeminiError, GeminiMcqLLM, GeminiSettings
from app.ingest.mcq_llm import McqLLM, OllamaMcqLLM
from app.ingest.page_text import score_text
from app.ingest.parse_sources import (
    Source,
    SourceParseError,
    document_pages,
    extracted_sources,
    pair_sources,
    pdf_parse_lock,
    verify_source,
)
from app.llm.local import LocalModelError
from app.models import McqOption, Paper, Question, SessionAnswer


@dataclass(frozen=True, slots=True)
class ReadyQuestion:
    number: int
    page: int
    parsed: ParsedQuestion | None
    raw_text: str
    correct: int
    confidence: float
    alternates: tuple[int, ...] = ()
    option_count: int = 4


@dataclass(frozen=True, slots=True)
class PaperPlan:
    source: Source
    scheme: Source
    correction: PaperCorrection
    questions: dict[int, ReadyQuestion]

    @property
    def status(self) -> str:
        return "ready" if len(self.questions) == self.correction.expected_questions else "partial"


def select_question_pages(pages: Mapping[int, str], correction: PaperCorrection) -> dict[int, str]:
    if correction.question_pages:
        if not set(correction.question_pages) <= pages.keys():
            raise SourceParseError("A configured question page is missing.")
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
            raise SourceParseError(f"Corrected question {number} points to a missing PDF page.")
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
            raise SourceParseError(
                f"Scheme document {scheme.id} is missing its configured key page."
            )
        selected_scheme = [scheme_pages[correction.scheme_pdf_page]]
    answers: dict[int, int | list[int]] = dict(
        read_answer_key(selected_scheme, correction.expected_questions)
    )
    answers.update(correction.answers)
    selected_pages = select_question_pages(paper_pages, correction)
    if not correction.page_transcripts.keys() <= selected_pages.keys():
        raise SourceParseError(
            f"Paper document {source.id} has a transcript outside its MCQ pages."
        )
    selected_pages.update(correction.page_transcripts)
    all_pages = {**paper_pages, **selected_pages}
    blocks = question_blocks(selected_pages, correction.expected_questions, correction.option_count)
    questions = {}
    verified_pages = correction.verified_page_starts
    if not set(verified_pages.values()) <= selected_pages.keys():
        raise SourceParseError("A verified MCQ page is outside the selected section.")
    for number, keyed in sorted(answers.items()):
        positions = [keyed] if isinstance(keyed, int) else keyed
        if number in correction.withhold or max(positions) > correction.option_count:
            continue
        first_number = max((start for start in verified_pages if start <= number), default=0)
        page = verified_pages.get(first_number)
        candidates = [block for block in blocks.get(number, []) if not page or block.page == page]
        parsed = load_parsed_question(number, candidates, all_pages, correction, model)
        if parsed is not None:
            item, found_page, raw, confidence = parsed
            if not all(choice.text.upper() in {"A", "B", "C", "D", "E"} for choice in item.options):
                questions[number] = ReadyQuestion(
                    number, found_page, item, raw, positions[0], confidence, tuple(positions[1:]),
                    correction.option_count,
                )
                continue
            page = page or found_page
        if page:
            questions[number] = ReadyQuestion(
                number, page, None, "", positions[0], 1.0, tuple(positions[1:]),
                correction.option_count,
            )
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
        if position > item.option_count:
            session.delete(option)
    session.flush()
    for position in range(1, item.option_count + 1):
        choice = item.parsed.options[position - 1] if item.parsed else None
        values = {
            "label": choice.label if choice else str(position),
            "text": choice.text if choice else "",
            "is_correct": position in (item.correct, *item.alternates),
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
        raise SourceParseError(f"Paper {paper.id} is not owned by the MCQ importer.")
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
            raise SourceParseError(f"Question {row.id} is not owned by the MCQ importer.")
        if number not in plan.questions:
            if session.scalar(select(SessionAnswer.id).where(
                SessionAnswer.question_id == row.id
            ).limit(1)):
                row.parse_confidence = 0
            else:
                session.delete(row)
    ids = {}
    for number, item in plan.questions.items():
        stem = item.parsed.stem if item.parsed else ""
        language = score_text(stem, "embedded").language or plan.source.language or "mixed"
        values = {
            "text": stem,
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
        scan_count = sum(not question.parsed for question in plan.questions.values())
        lines.extend(
            [
                f"## Paper document {plan.source.id} and scheme document {plan.scheme.id}",
                "",
                f"{len(plan.questions)} of {plan.correction.expected_questions} questions saved "
                f"with verified accepted options ({scan_count}"
                f" read from the original PDF). Status **{plan.status}**.",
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
    with pdf_parse_lock(engine) as connection:
        overrides = {key: value.scheme_document_id for key, value in corrections.papers.items()}
        pairs = pair_sources(extracted_sources(connection), overrides)
        if not pairs:
            raise SourceParseError("Extract matched paper and scheme documents before parsing.")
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
                    verify_source(session, source)
                saved[plan.source.id] = save_paper(session, plan)
        for subject in sorted({plan.source.subject for plan in plans}):
            report = review_report(
                [plan for plan in plans if plan.source.subject == subject], saved
            )
            write_if_changed(root / "docs" / f"parse-review-mcq-{subject}.md", report)
        return plans


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Parse MCQ questions and match marking-scheme keys."
    )
    models = parser.add_mutually_exclusive_group()
    models.add_argument("--llm-model", help="Use this local Ollama model for secondary parsing.")
    models.add_argument("--gemini", action="store_true", help="Send OCR snippets to Gemini.")
    args = parser.parse_args()
    try:
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        try:
            model: McqLLM | None = None
            if args.llm_model:
                model = OllamaMcqLLM(args.llm_model)
            elif args.gemini:
                model = GeminiMcqLLM(GeminiSettings())
            plans = build_mcqs(Path.cwd(), engine, model)
        finally:
            engine.dispose()
    except (SourceParseError, LocalModelError, GeminiError, OSError) as exc:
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
