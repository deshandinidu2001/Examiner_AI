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
from app.ingest.essay import (
    EssayItem,
    ItemKey,
    ScoredPoint,
    numbered_blocks,
    paper_block,
    parse_items,
    parse_points,
)
from app.ingest.essay import parts as part_labels
from app.ingest.essay_corrections import EssayPaperCorrection
from app.ingest.inventory import write_if_changed
from app.ingest.mcq import clean
from app.ingest.mcq_corrections import load_corrections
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
from app.ingest.topics import OllamaTopicLLM, TopicLLM, tag_questions
from app.llm.local import LocalModelError
from app.models import Paper, Question, RubricPoint


@dataclass(frozen=True, slots=True)
class EssayPlan:
    paper: Source
    scheme: Source
    settings: EssayPaperCorrection
    items: dict[ItemKey, EssayItem]
    rubrics: dict[ItemKey, tuple[ScoredPoint, ...]]
    review_keys: set[ItemKey]

    @property
    def status(self) -> str:
        if (
            self.settings.total_marks is not None
            and self.review_keys == self.items.keys()
            and all(self.issue(key) == "balanced" for key in self.review_keys)
        ):
            return "ready"
        return "partial"

    def issue(self, key: ItemKey) -> str:
        item, points = self.items.get(key), self.rubrics.get(key, ())
        if item is None:
            return "missing prompt or marks"
        if not points:
            return "missing rubric"
        if total(points) != item.marks:
            return "mark mismatch"
        return "balanced"


def total(points: Sequence[ScoredPoint]) -> Decimal:
    return sum((point.marks for point in points), Decimal())


def pages_at(pages: Mapping[int, str], expected: Sequence[int]) -> dict[int, str]:
    if not set(expected) <= pages.keys():
        raise SourceParseError("A configured essay or marking scheme page is missing.")
    return {page: pages[page] for page in expected}


def plan_essay(
    paper: Source,
    scheme: Source,
    paper_text: Mapping[int, str],
    scheme_text: Mapping[int, str],
    settings: EssayPaperCorrection,
) -> EssayPlan:
    paper_pages = settings.paper_pages or sorted(page for page in paper_text if page > 4)
    selected = pages_at(paper_text, paper_pages)
    selected.update(settings.paper_transcripts)
    questions = numbered_blocks(selected, settings.expected_questions, settings.paper_numbers)
    keys = numbered_blocks(
        pages_at(scheme_text, settings.scheme_pages),
        settings.expected_questions,
        settings.scheme_numbers,
    )
    items: dict[ItemKey, EssayItem] = {}
    rubrics: dict[ItemKey, tuple[ScoredPoint, ...]] = {}
    review_keys: set[ItemKey] = set()
    for number in range(1, settings.expected_questions + 1):
        block = paper_block(questions.get(number, []))
        if block is None:
            review_keys.add((number, ""))
            continue
        parsed = parse_items(block)
        items.update(parsed)
        labels = part_labels(block.raw)
        if (number, "") in parsed or not labels:
            review_keys.add((number, ""))
        else:
            review_keys.update((number, part.label) for part in labels)
    for blocks in keys.values():
        if len(blocks) == 1:
            rubrics.update(parse_points(blocks[0]))
    corrected_numbers = {corrected.number for corrected in settings.parts}
    for corrected in settings.parts:
        key = corrected.key
        candidates = questions.get(corrected.number, [])
        existing = items.get(key)
        if corrected.part and (corrected.number, "") in items:
            items.pop((corrected.number, ""))
            for block in candidates:
                review_keys.update(
                    (corrected.number, part.label) for part in part_labels(block.raw)
                )
        raw = next(
            (block.raw for block in candidates if block.page == corrected.source_pdf_page),
            paper_text[corrected.source_pdf_page],
        )
        items[key] = EssayItem(
            corrected.number,
            corrected.part,
            corrected.source_pdf_page,
            clean(corrected.stem),
            existing.raw if existing else raw,
            corrected.marks,
            "structured" if corrected.part else "essay",
            1.0,
        )
        if corrected.rubric:
            rubrics[key] = tuple(
                ScoredPoint(clean(point.text), point.marks) for point in corrected.rubric
            )
        review_keys.add(key)
    for number in corrected_numbers:
        if (number, "") not in items:
            review_keys.discard((number, ""))
    return EssayPlan(paper, scheme, settings, items, rubrics, review_keys | rubrics.keys())


def update_rubric(session: Session, question_id: int, matched: Sequence[ScoredPoint]) -> None:
    stored = {
        point.position: point
        for point in session.scalars(
            select(RubricPoint).where(RubricPoint.question_id == question_id)
        )
    }
    for index, point in enumerate(matched, 1):
        if index in stored:
            stored[index].text, stored[index].marks = point.text, point.marks
        else:
            session.add(
                RubricPoint(
                    question_id=question_id, position=index, text=point.text, marks=point.marks
                )
            )
    for position, point in stored.items():
        if position > len(matched):
            session.delete(point)


def save_essay(session: Session, plan: EssayPlan) -> dict[ItemKey, int]:
    paper = session.scalars(
        select(Paper).where(
            Paper.document_id == plan.paper.id,
            Paper.type == "essay",
        )
    ).one_or_none()
    if paper is None:
        if not plan.items:
            return {}
        paper = Paper(
            document_id=plan.paper.id,
            subject_id=plan.paper.subject_id,
            year=plan.paper.year,
            type="essay",
        )
        session.add(paper)
    elif paper.parse_status is None:
        raise SourceParseError(f"Paper {paper.id} is not owned by the essay importer.")
    paper.scheme_document_id = plan.scheme.id
    paper.duration_minutes = plan.settings.duration_minutes
    paper.expected_question_count = plan.settings.expected_questions
    paper.parse_status = plan.status
    observed_marks = sum((item.marks for item in plan.items.values()), Decimal())
    paper.total_marks = plan.settings.total_marks or observed_marks or paper.total_marks
    session.flush()

    existing = {
        (row.number, row.part): row
        for row in session.scalars(select(Question).where(Question.paper_id == paper.id))
    }
    for key, question in existing.items():
        if question.parse_confidence is None:
            raise SourceParseError(f"Question {question.id} is not owned by the essay importer.")
        if key not in plan.items:
            session.delete(question)
    saved = {}
    for key, item in sorted(plan.items.items()):
        question = existing.get(key)
        if question is None:
            question = Question(
                paper_id=paper.id,
                subject_id=plan.paper.subject_id,
                number=item.number,
                part=item.part,
            )
            session.add(question)
        question.type, question.text, question.marks = item.kind, item.text, item.marks
        question.raw_text, question.source_pdf_page = item.raw, item.page
        question.parse_confidence = item.confidence
        question.language = (
            score_text(item.text, "embedded").language or plan.paper.language or "mixed"
        )
        session.flush()
        points = plan.rubrics[key] if plan.issue(key) == "balanced" else ()
        update_rubric(session, question.id, points)
        saved[key] = question.id
    return saved


def report(
    plans: Sequence[EssayPlan],
    saved: Mapping[int, Mapping[ItemKey, int]],
    tags: Sequence[tuple[int, int | None, float | None]],
) -> str:
    lines = ["# Essay parse review", "", "Only balanced rubrics are saved.", ""]
    for plan in plans:
        lines.extend(
            [
                f"## Paper document {plan.paper.id} and scheme document {plan.scheme.id}",
                "",
                f"Status **{plan.status}**.",
                "",
                "| Number | Part | Question ID | Confidence | Marks | Rubric marks | Status |",
                "| ---: | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for key in sorted(plan.review_keys):
            item, points = plan.items.get(key), plan.rubrics.get(key, ())
            question_id = saved[plan.paper.id].get(key, "—")
            confidence = f"{item.confidence:.2f}" if item else "—"
            marks = str(item.marks) if item else "—"
            rubric_marks = str(total(points)) if points else "—"
            lines.append(
                f"| {key[0]} | {key[1] or '—'} | {question_id} | {confidence} | {marks} | "
                f"{rubric_marks} | {plan.issue(key)} |"
            )
        lines.append("")
    lines.extend(
        [
            "## Topic classification",
            "",
            "| Question ID | Topic ID | Confidence |",
            "| ---: | ---: | ---: |",
        ]
    )
    for question_id, topic_id, confidence in tags:
        score = f"{confidence:.2f}" if confidence is not None else "—"
        lines.append(f"| {question_id} | {topic_id or '—'} | {score} |")
    return "\n".join([*lines, ""])


def build_essays(root: Path, engine: Engine, model: TopicLLM | None = None) -> list[EssayPlan]:
    corrections = load_corrections(root / "data" / "corrections.yaml")
    with pdf_parse_lock(engine) as connection:
        overrides = {
            key: value.scheme_document_id for key, value in corrections.essay_papers.items()
        }
        pairs = pair_sources(extracted_sources(connection), overrides)
        if not pairs:
            raise SourceParseError("Extract matched paper and scheme documents before parsing.")
        plans = [
            plan_essay(
                paper,
                scheme,
                document_pages(connection, paper),
                document_pages(connection, scheme),
                corrections.essay_papers.get(paper.id, EssayPaperCorrection()),
            )
            for paper, scheme in pairs
        ]
        saved = {}
        with Session(engine) as session, session.begin():
            for plan in plans:
                for source in (plan.paper, plan.scheme):
                    verify_source(session, source)
                saved[plan.paper.id] = save_essay(session, plan)
            tags = tag_questions(session, corrections.topic_overrides, model)
        for subject, slug in sorted(
            {(plan.paper.subject_id, plan.paper.subject) for plan in plans}
        ):
            current = [plan for plan in plans if plan.paper.subject_id == subject]
            write_if_changed(
                root / "docs" / f"parse-review-essay-{slug}.md",
                report(current, saved, tags.get(subject, [])),
            )
        return plans


def main() -> int:
    parser = argparse.ArgumentParser(description="Import essay questions, rubrics, and topics.")
    parser.add_argument("--topic-model", help="Use a local Ollama model for uncertain topic tags.")
    args = parser.parse_args()
    try:
        engine = create_engine(DatabaseSettings().url(), hide_parameters=True)
        try:
            model = OllamaTopicLLM(args.topic_model) if args.topic_model else None
            plans = build_essays(Path.cwd(), engine, model)
        finally:
            engine.dispose()
    except (SourceParseError, LocalModelError, OSError) as exc:
        print(f"Essay parsing failed. {exc}", file=sys.stderr)
        return 1
    except (ValidationError, yaml.YAMLError, SQLAlchemyError):
        print("Essay parsing could not use the local corrections or PostgreSQL.", file=sys.stderr)
        return 1
    for plan in plans:
        balanced = sum(plan.issue(key) == "balanced" for key in plan.review_keys)
        print(
            f"Paper document {plan.paper.id}. {len(plan.items)} parsed parts, "
            f"{balanced} balanced rubrics, status {plan.status}."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
