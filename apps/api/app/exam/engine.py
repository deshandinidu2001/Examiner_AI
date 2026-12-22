from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import ColumnElement, case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.exam.booklet import prepare_booklet
from app.exam.chapters import chapters, match_question
from app.exam.paper_focus import question_focus
from app.exam.science_2025 import corrected_question_region, question_html
from app.models import (
    Attempt,
    Document,
    ExamSession,
    Grade,
    McqOption,
    Paper,
    Question,
    RubricPoint,
    SessionAnswer,
    Subject,
    TextbookChunk,
    Topic,
)
from app.schemas.exam import (
    Advance,
    ExamQuestion,
    ExamResult,
    ExamView,
    Mode,
    OptionInfo,
    PaperHeading,
    ResultItem,
    SaveAnswer,
    Setup,
    TopicResult,
)
from app.services.progress import record_topic

TOTAL_GRACE = timedelta(seconds=5)
QUESTION_GRACE = timedelta(seconds=2)


def chapter_bank(session: Session, subject: int):
    contents, candidates, chunks, mapped = chapters(session, subject)
    index = {c.id: c for c in contents}
    matches: dict[int, list[int]] = defaultdict(list)
    seen = set()
    rows = session.execute(
        select(Question, Paper.year, Document.sha256)
        .join(Paper, Paper.id == Question.paper_id)
        .join(Document, Document.id == Paper.document_id)
        .where(Question.subject_id == subject, Paper.subject_id == subject,
               Question.source == "past_paper", eligibility("mcq"))
        .order_by(Paper.year.desc(), Paper.id, Question.number)
    )
    for question, year, checksum in rows:
        identity = (checksum, question.number, question.part)
        if identity in seen:
            continue
        key = match_question(question, candidates, chunks, mapped)
        if key is not None:
            seen.add(identity)
            matches[key].append(question.id)
            counts = index[key].years
            counts[year] = counts.get(year, 0) + 1
    return contents, matches


def eligibility(mode: Mode) -> ColumnElement[bool]:
    options = (
        select(func.count())
        .where(McqOption.question_id == Question.id)
        .correlate(Question)
        .scalar_subquery()
    )
    mcq = (
        (Question.type == "mcq")
        & (func.coalesce(Question.parse_confidence, 1) > 0)
        & (options >= 2)
        & exists().where(McqOption.question_id == Question.id, McqOption.is_correct)
    )
    essay = Question.type.in_(("essay", "structured")) & exists().where(
        RubricPoint.question_id == Question.id
    )
    return mcq if mode == "mcq" else essay if mode == "essay" else mcq | essay


def eligible_questions(session: Session, setup: Setup) -> tuple[list[Question], int]:
    paper = session.get(Paper, setup.paper_id) if setup.source == "paper" else None
    if setup.source == "paper" and paper is None:
        raise HTTPException(404, "Paper not found.")
    query = select(Question)
    minutes = 0
    if paper is not None:
        papers = [paper]
        if setup.mode == "full":
            papers = list(
                session.scalars(select(Paper).where(Paper.document_id == paper.document_id))
            )
        query = query.where(Question.paper_id.in_([item.id for item in papers]))
        minutes = sum(item.duration_minutes for item in papers)
    else:
        query = query.where(Question.subject_id == setup.subject_id)
    if setup.chapter_id and setup.subject_id:
        _, bank = chapter_bank(session, setup.subject_id)
        query = query.where(Question.id.in_(bank.get(setup.chapter_id, [])))
    elif setup.source == "topic" or setup.years:
        query = query.where(Question.topic_id == setup.topic_id)
    if setup.years:
        query = (
            query.join(Paper)
            .where(Question.source == "past_paper", Paper.year.in_(setup.years))
            .order_by(Paper.year.desc(), Paper.id)
        )
    query = query.where(*question_bank_filters(setup.year, setup.question_source))
    if setup.retry_id:
        query = query.where(Question.id == setup.retry_id)
    if setup.generated_ids:
        query = query.where(Question.id.in_(setup.generated_ids), Question.source == "generated")
    if setup.generated_question_id:
        query = query.where(
            Question.id == setup.generated_question_id, Question.source == "generated"
        )
    if setup.source == "lecture" and setup.lecture_topic:
        value = setup.lecture_topic.strip()
        query = query.where(
            or_(
                Question.text.icontains(value, autoescape=True),
                exists().where(
                    Topic.id == Question.topic_id, Topic.name.icontains(value, autoescape=True)
                ),
            )
        )

    query = query.where(eligibility(setup.mode)).order_by(
        case((Question.type == "mcq", 0), else_=1), Question.number, Question.part, Question.id
    )
    rows = list(session.scalars(query if setup.years else query.limit(100)))
    count = setup.question_count or len(setup.generated_ids or rows)
    if count < 1 or count > len(rows):
        raise HTTPException(422, "The selected source has too few eligible questions.")
    if setup.mode != "full":
        return rows[:count], minutes

    choices = [item for item in rows if item.type == "mcq"]
    writing = rows[len(choices) :]
    if not choices or not writing or count < 2:
        raise HTTPException(422, "A full paper needs both MCQ and essay questions.")
    mcq_count = max(count - len(writing), min(len(choices), max(1, count - 1)))
    return [*choices[:mcq_count], *writing[: count - mcq_count]], minutes


def question_bank_filters(
    year: int | None, origin: str | None,
) -> list[ColumnElement[bool]]:
    filters = []
    if year:
        filters.append(exists().where(Paper.id == Question.paper_id, Paper.year == year))
    if origin:
        filters.append(Question.source == origin)
    return filters


def timer_settings(
    setup: Setup, count: int, paper_minutes: int
) -> tuple[int, int | None, str | None]:
    total = setup.total_seconds or (
        paper_minutes * 60 if paper_minutes else count * (60 if setup.mode == "mcq" else 180)
    )
    minimum = 15 if setup.mode == "mcq" else 120
    if total < minimum:
        raise HTTPException(422, f"Set at least {minimum} seconds for this exam.")
    if setup.timer_mode == "total_only":
        return total, None, None
    seconds = setup.per_question_seconds or total // count
    if seconds < minimum or seconds * count > total:
        raise HTTPException(
            422, "The per-question timing must fit the total time and minimum limit."
        )
    rule = setup.on_expiry or ("lock_and_advance" if setup.mode == "mcq" else "warn_only")
    return total, seconds, rule


@dataclass(slots=True)
class RunningExam:
    transaction: Session
    record: ExamSession
    rows: list[tuple[SessionAnswer, Question]]

    @property
    def in_booklet(self) -> bool:
        return self.record.booklet is not None and self.record.current_position > len(self.rows)

    @property
    def current(self) -> SessionAnswer:
        return self.rows[self.record.current_position - 1][0]

    def activate(self, position: int, time: datetime) -> None:
        self.record.current_position = position
        self.record.active_since = time
        if self.in_booklet:
            return
        active = self.current
        if active.question_started_at is None:
            active.question_started_at = time
            if self.record.per_question_seconds is not None:
                active.question_deadline_at = time + timedelta(
                    seconds=self.record.per_question_seconds
                )

    def active_seconds(self, time: datetime) -> int:
        since = self.record.active_since or self.record.started_at
        cutoff = self.record.deadline_at
        if self.record.on_expiry == "lock_and_advance" and self.current.question_deadline_at:
            cutoff = min(cutoff, self.current.question_deadline_at)
        return max(0, int((min(time, cutoff) - since).total_seconds()))

    def settle(self, time: datetime) -> None:
        if not self.in_booklet:
            self.current.time_spent += self.active_seconds(time)
        self.record.active_since = time

    def synchronize(self, now: datetime) -> None:
        if self.record.status != "active":
            return
        if self.record.on_expiry == "lock_and_advance":
            while (
                self.current.question_deadline_at
                and self.current.question_deadline_at + QUESTION_GRACE <= now
            ):
                transition = self.current.question_deadline_at + QUESTION_GRACE
                if transition >= self.record.deadline_at:
                    break
                if self.record.current_position == len(self.rows):
                    self.finish(transition, "expired")
                    return
                self.settle(transition)
                self.current.locked_at = transition
                self.activate(self.record.current_position + 1, transition)
        if self.record.deadline_at + TOTAL_GRACE <= now:
            self.finish(now, "expired")

    def options(self) -> dict[int, list[McqOption]]:
        grouped: dict[int, list[McqOption]] = defaultdict(list)
        ids = [row.question_id for row, question in self.rows if question.type == "mcq"]
        if ids:
            options = self.transaction.scalars(
                select(McqOption).where(McqOption.question_id.in_(ids)).order_by(McqOption.position)
            )
            for option in options:
                grouped[option.question_id].append(option)
        return grouped

    def finish(self, now: datetime, status: str = "submitted") -> None:
        if self.record.status != "active":
            return
        self.settle(now)
        self.record.status = status
        options = self.options()
        attempt = Attempt(
            session_id=self.record.id,
            created_at=now,
            possible_marks=sum(q.marks for _, q in self.rows),
            earned_marks=Decimal(),
        )
        self.transaction.add(attempt)
        self.transaction.flush()
        for row, question in self.rows:
            if question.type != "mcq":
                continue
            correct = [item.id for item in options[question.id] if item.is_correct]
            awarded = (
                question.marks
                if row.selected_option_id in correct
                else Decimal()
            )
            self.transaction.add(
                Grade(
                    attempt_id=attempt.id,
                    session_answer_id=row.id,
                    awarded_marks=awarded,
                    possible_marks=question.marks,
                    feedback={
                        "correct_option_id": correct[0] if correct else None,
                        "correct_option_ids": correct,
                    },
                )
            )
            attempt.earned_marks += awarded
            record_topic(
                self.transaction, self.record.user_id, question.topic_id, awarded, question.marks
            )

    def public_view(self, now: datetime) -> ExamView:
        deadline = None if self.in_booklet else self.current.question_deadline_at
        warning = bool(deadline and deadline <= now and self.record.on_expiry == "warn_only")
        all_options = self.options()
        paper = self.transaction.get(Paper, self.record.paper_id) if self.record.paper_id else None
        paper_ids = {question.paper_id for _, question in self.rows if question.paper_id}
        sources = {
            row.id: row for row in self.transaction.execute(
                select(Paper.id, Paper.document_id, Paper.year, Document.sha256, Document.path)
                .join(Document, Paper.document_id == Document.id)
                .where(Paper.id.in_(paper_ids))
            )
        } if paper_ids else {}
        topic_ids = {question.topic_id for _, question in self.rows if question.topic_id}
        topics = dict(self.transaction.execute(
            select(Topic.id, Topic.name).where(Topic.id.in_(topic_ids))
        ).all()) if topic_ids else {}
        focus = question_focus() if sources else {}
        response = []
        for row, question in self.rows:
            show = (
                self.record.on_expiry != "lock_and_advance"
                or row.position <= self.record.current_position
            )
            extra = (
                self.active_seconds(now)
                if row.position == self.record.current_position and self.record.status == "active"
                else 0
            )
            origin = sources.get(question.paper_id) if show else None
            regions = None
            transcription = None
            if origin and question.source_pdf_page and question.type == "mcq":
                regions = corrected_question_region(origin.sha256, question.number) or focus.get(
                    origin.sha256, {}
                ).get(question.source_pdf_page, {}).get(
                    question.number
                )
            if origin and question.type == "mcq" and row.position == self.record.current_position:
                transcription = question_html(origin.path, question.number)
            response.append(
                ExamQuestion(
                    id=question.id,
                    number=question.number,
                    part=question.part,
                    position=row.position,
                    type=question.type,
                    source=question.source,
                    text=question.text if show else None,
                    source_pdf_page=question.source_pdf_page if show else None,
                    source_document_id=origin.document_id if origin else None,
                    source_year=origin.year if origin else None,
                    source_regions=regions,
                    transcription_html=transcription,
                    topic_name=topics.get(question.topic_id) if show else None,
                    marks=question.marks,
                    options=[
                        OptionInfo(
                            id=item.id, position=item.position, label=item.label, text=item.text,
                        )
                        for item in all_options.get(question.id, [])
                    ]
                    if show
                    else [],
                    selected_option_id=row.selected_option_id,
                    answer_text=row.answer_text,
                    flagged=row.flagged,
                    locked=row.locked_at is not None,
                    question_deadline_at=row.question_deadline_at,
                    time_spent=row.time_spent + extra,
                )
            )
        return ExamView(
            booklet=self.record.booklet,
            id=self.record.id,
            status=self.record.status,
            mode=self.record.mode,
            timer_mode=self.record.timer_mode,
            on_expiry=self.record.on_expiry,
            current_position=self.record.current_position,
            started_at=self.record.started_at,
            deadline_at=self.record.deadline_at,
            server_now=now,
            question_warning=warning,
            paper=PaperHeading(
                document_id=paper.document_id, year=paper.year,
                expected_questions=paper.expected_question_count,
            ) if paper else None,
            questions=response,
        )

    def require_active(self) -> None:
        if self.record.status != "active":
            self.transaction.commit()
            raise HTTPException(409, "The session has ended.")

    def save(self, question_id: int, update: SaveAnswer, now: datetime) -> None:
        self.require_active()
        match = next(
            ((answer, question) for answer, question in self.rows if question.id == question_id),
            None,
        )
        if match is None:
            raise HTTPException(404, "Question not in this session.")
        answer, question = match
        if answer.locked_at or (
            self.record.on_expiry == "lock_and_advance"
            and answer.position != self.record.current_position
        ):
            self.transaction.commit()
            raise HTTPException(409, "That question is locked.")
        if "option_id" in update.model_fields_set:
            if question.type != "mcq" or (
                update.option_id is not None
                and not any(
                    item.id == update.option_id for item in self.options().get(question.id, [])
                )
            ):
                raise HTTPException(422, "Select an option from this MCQ.")
            answer.selected_option_id = update.option_id
        if "answer_text" in update.model_fields_set:
            if question.type == "mcq":
                raise HTTPException(422, "Select an option for an MCQ.")
            answer.answer_text = update.answer_text
        if update.flagged is not None:
            answer.flagged = update.flagged

    def advance(self, move: Advance, now: datetime) -> None:
        self.require_active()
        if now >= self.record.deadline_at:
            raise HTTPException(409, "The session timer has ended.")
        target = move.position or self.record.current_position + 1
        if target > len(self.rows) + int(self.record.booklet is not None):
            raise HTTPException(422, "There is no question at that position.")
        if target == self.record.current_position:
            return
        if self.record.on_expiry == "lock_and_advance":
            if target != self.record.current_position + 1:
                self.transaction.commit()
                raise HTTPException(409, "The next unlocked question is required.")
            self.current.locked_at = now
        self.settle(now)
        self.activate(target, now)

    def result(self) -> ExamResult:
        attempt = self.transaction.scalar(
            select(Attempt).where(Attempt.session_id == self.record.id)
        )
        if attempt is None:
            raise HTTPException(409, "Submit the session to see its results.")
        scores = {
            grade.session_answer_id: grade
            for grade in self.transaction.scalars(
                select(Grade).where(Grade.attempt_id == attempt.id)
            )
        }
        topics: dict[int, list[Decimal]] = defaultdict(lambda: [Decimal(), Decimal()])
        items = []
        db = self.transaction
        paper = db.get(Paper, self.record.paper_id) if self.record.paper_id else None
        subject = db.get(Subject, paper.subject_id if paper else self.rows[0][1].subject_id)
        options = self.options()
        years = dict(db.execute(select(Paper.id, Paper.year).where(
            Paper.id.in_({q.paper_id for _, q in self.rows if q.paper_id})
        )).all())
        previous: dict[int, Decimal] = {}
        if self.record.activity == "weekly":
            for question_id, marks in db.execute(
                select(SessionAnswer.question_id, Grade.awarded_marks)
                .select_from(Grade).join(Attempt).join(ExamSession)
                .join(SessionAnswer, Grade.session_answer_id == SessionAnswer.id)
                .where(
                    ExamSession.user_id == self.record.user_id, Attempt.id < attempt.id,
                    SessionAnswer.question_id.in_([question.id for _, question in self.rows]),
                ).order_by(Attempt.id.desc())
            ):
                previous.setdefault(question_id, marks)
        practice_rubrics: dict[int, list[str]] = defaultdict(list)
        if self.record.activity:
            for point in db.scalars(select(RubricPoint).where(
                RubricPoint.question_id.in_([question.id for _, question in self.rows])
            ).order_by(RubricPoint.position)):
                practice_rubrics[point.question_id].append(f"{point.text} ({point.marks:g})")
        for row, question in self.rows:
            grade = scores.get(row.id)
            feedback = (grade.feedback or {}) if grade else {}
            if grade and question.topic_id is not None:
                topics[question.topic_id][0] += grade.awarded_marks
                topics[question.topic_id][1] += grade.possible_marks
            choices = {o.id:o.position for o in options.get(question.id, [])}
            reference = None
            if question.type == "mcq" and question.reference_chunk_id:
                chunk = db.get(TextbookChunk, question.reference_chunk_id)
                if chunk:
                    reference = dict(document_id=chunk.document_id, pdf_page=chunk.pdf_page,
                                     book=chunk.book, chapter=chunk.chapter, section=chunk.section)
            items.append(
                ResultItem(
                    flagged=row.flagged, number=question.number,
                    year=years.get(question.paper_id), chosen=choices.get(row.selected_option_id),
                    accepted=[p for oid,p in choices.items() if oid in feedback.get(
                        "correct_option_ids", [feedback.get("correct_option_id")])],
                    explanation=question.model_answer if question.type == "mcq" or (
                        self.record.activity
                    ) else None,
                    previous_awarded=previous.get(question.id),
                    self_review=practice_rubrics.get(question.id, []),
                    reference=reference,
                    question_id=question.id,
                    position=row.position,
                    awarded=grade.awarded_marks if grade else None,
                    possible=question.marks,
                    selected_option_id=row.selected_option_id,
                    correct_option_id=feedback.get("correct_option_id"),
                    correct_option_ids=feedback.get("correct_option_ids", [
                        feedback["correct_option_id"],
                    ] if feedback.get("correct_option_id") else []),
                    time_spent=row.time_spent,
                    topic_id=question.topic_id,
                    feedback=feedback or None,
                )
            )
        return ExamResult(
            subject_id=subject.id, slug=subject.slug, subject_en=subject.name_en,
            subject_si=subject.name_si, mode=self.record.mode,
            year=paper.year if paper else None, paper_id=self.record.paper_id,
            activity=self.record.activity, lesson_id=self.record.lesson_id,
            elapsed=max(0,int((min(attempt.created_at,self.record.deadline_at)
                               - self.record.started_at).total_seconds())),
            booklet=self.record.booklet,
            session_id=self.record.id,
            attempt_id=attempt.id,
            earned_marks=attempt.earned_marks,
            possible_marks=attempt.possible_marks,
            pending=not self.record.activity and len(scores) < len(self.rows),
            questions=items,
            topics=[
                TopicResult(topic_id=key, awarded=values[0], possible=values[1])
                for key, values in sorted(topics.items())
            ],
        )


def lock_exam(session: Session, session_id: int, user_id: int | None = None) -> RunningExam:
    query = select(ExamSession).where(ExamSession.id == session_id)
    if user_id is not None:
        query = query.where(ExamSession.user_id == user_id)
    exam = session.scalar(query.with_for_update())
    if exam is None:
        raise HTTPException(404, "Session not found.")
    records = session.execute(
        select(SessionAnswer, Question)
        .join_from(SessionAnswer, Question)
        .where(SessionAnswer.session_id == session_id)
        .order_by(SessionAnswer.position)
    )
    rows = [(answer, question) for answer, question in records]
    if exam.current_position > len(rows) + int(exam.booklet is not None):
        raise HTTPException(409, "The session has no active question.")
    return RunningExam(session, exam, rows)


def start_exam(session: Session, user_id: int, setup: Setup, now: datetime) -> RunningExam:
    booklet = None
    if setup.booklet:
        paper = session.get(Paper, setup.paper_id)
        whole_booklet = bool(
            paper and paper.type == "essay"
            and (paper.reviewed_booklet or {}).get("section") == "whole"
        )
        expected_type = "essay" if setup.mode == "essay" or whole_booklet else "mcq"
        if (
            not paper or setup.subject_id not in (None, paper.subject_id)
            or paper.type != expected_type
        ):
            raise HTTPException(422, "Choose the matching paper type.")
        writing = session.scalars(select(Paper).where(
            Paper.document_id == paper.document_id, Paper.type == "essay",
            Paper.year == paper.year, Paper.subject_id == paper.subject_id,
        )).one_or_none()
        if not writing:
            raise HTTPException(422, "Part II is unavailable.")
        booklet = prepare_booklet(session, writing)
        questions, paper_minutes = [], writing.duration_minutes
        if setup.mode == "full" and not whole_booklet:
            mcq = setup.model_copy(update={"mode": "mcq"})
            questions, minutes = eligible_questions(session, mcq)
            paper_minutes += minutes
    else:
        questions, paper_minutes = eligible_questions(session, setup)
    return open_exam(session, user_id, setup, now, questions, paper_minutes, booklet=booklet)


def open_exam(
    session: Session, user_id: int, setup: Setup, now: datetime, questions: list[Question],
    paper_minutes: int = 0, *, booklet: dict | None = None,
    activity: str | None = None, lesson_id: int | None = None,
) -> RunningExam:
    total, seconds, rule = timer_settings(setup, len(questions), paper_minutes)
    record = ExamSession(
        booklet=booklet, lesson_id=lesson_id, activity=activity,
        user_id=user_id,
        paper_id=setup.paper_id if setup.source == "paper" else None,
        mode=setup.mode,
        timer_mode=setup.timer_mode,
        on_expiry=rule,
        per_question_seconds=seconds,
        started_at=now,
        deadline_at=now + timedelta(seconds=total),
        status="active",
    )
    session.add(record)
    session.flush()
    rows = [
        (SessionAnswer(session_id=record.id, question_id=q.id, position=index), q)
        for index, q in enumerate(questions, 1)
    ]
    session.add_all([item for item, _ in rows])
    session.flush()
    exam = RunningExam(session, record, rows)
    exam.activate(1, now)
    return exam
