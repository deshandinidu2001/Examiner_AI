from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.exam.booklet import matched_pair
from app.exam.chapters import Contents
from app.exam.engine import chapter_bank, eligibility, lock_exam, question_bank_filters, start_exam
from app.exam.worker import enqueue_expiry
from app.models import ExamSession, Paper, Question, Topic, User
from app.schemas.exam import (
    Advance,
    ExamResult,
    ExamView,
    LectureTopic,
    LectureYear,
    Mode,
    PaperOption,
    ResumableExam,
    SaveAnswer,
    Setup,
    TopicOption,
)
from app.services.auth import auth_engine, current_user

router = APIRouter()
Store = Annotated[Engine, Depends(auth_engine)]
Actor = Annotated[User, Depends(current_user)]


def utc_now() -> datetime:
    return datetime.now(UTC)


def scheduler() -> Callable[[int, datetime], Awaitable[None]]:
    return enqueue_expiry


Clock = Annotated[datetime, Depends(utc_now)]
Schedule = Annotated[Callable[[int, datetime], Awaitable[None]], Depends(scheduler)]


@router.get("/exam/chapters")
def contents(subject_id: int, engine: Store, user: Actor) -> list[Contents]:
    with Session(engine) as session:
        return chapter_bank(session, subject_id)[0]


@router.get("/exam/papers")
def available_papers(engine: Store, user: Actor) -> list[PaperOption]:
    with Session(engine) as session:
        rows = session.execute(
            select(Paper, func.count(Question.id))
            .outerjoin(Question, (Question.paper_id == Paper.id) & eligibility("full"))
            .group_by(Paper.id)
            .order_by(Paper.subject_id, Paper.year.desc(), Paper.type)
        )
        options = []
        for paper, count in rows:
            booklet = paper.type == "essay" and matched_pair(session, paper) is not None
            if not count and not booklet:
                continue
            options.append(
                PaperOption(
                    booklet=booklet,
                    whole_booklet=(
                        booklet and (paper.reviewed_booklet or {}).get("section") == "whole"
                    ),
                    id=paper.id,
                    document_id=paper.document_id,
                    subject_id=paper.subject_id,
                    year=paper.year,
                    type=paper.type,
                    status=paper.parse_status,
                    duration_minutes=paper.duration_minutes,
                    available_questions=paper.expected_question_count
                    if booklet and paper.expected_question_count
                    else count,
                )
            )
        return options


@router.get("/exam/resume")
def resumable_exam(
    engine: Store, user: Actor, now: Clock, preferred: int | None = None,
    subject_id: int | None = None,
) -> ResumableExam | None:
    candidates = (
        select(ExamSession.id)
        .where(
            ExamSession.user_id == user.id,
            ExamSession.status == "active",
            ExamSession.activity.is_(None),
            ExamSession.deadline_at > now,
        )
        .order_by(
            (ExamSession.id == preferred).desc(),
            ExamSession.started_at.desc(),
            ExamSession.id.desc(),
        )
    )
    with Session(engine) as session, session.begin():
        for session_id in session.scalars(candidates):
            exam = lock_exam(session, session_id, user.id)
            # Per-question locks may have ended the exam before the total deadline.
            exam.synchronize(now)
            record = exam.record
            if record.status != "active":
                continue
            paper = session.get(Paper, record.paper_id) if record.paper_id else None
            subject = paper.subject_id if paper else exam.rows[0][1].subject_id
            if subject_id is not None and subject_id != subject:
                continue
            return ResumableExam(
                id=record.id,
                mode=record.mode,
                subject_id=subject,
                year=paper.year if paper else None,
                remaining_seconds=max(1, int((record.deadline_at - now).total_seconds())),
            )
    return None


@router.post("/sessions", status_code=201)
def create_session(
    setup: Setup,
    engine: Store,
    user: Actor,
    now: Clock,
    background: BackgroundTasks,
    queue: Schedule,
) -> ExamView:
    with Session(engine) as session, session.begin():
        exam = start_exam(session, user.id, setup, now)
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view


@router.get("/exam/topics")
def available_topics(
    engine: Store,
    user: Actor,
    subject_id: Annotated[int, Query(gt=0)],
    mode: Mode | None = None,
    year: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    origin: Literal["past_paper", "generated"] | None = None,
) -> list[TopicOption]:
    with Session(engine) as session:
        query = (
            select(Topic.id, Topic.name, func.count(Question.id))
            .join_from(Topic, Question, Question.topic_id == Topic.id)
            .where(
                Topic.subject_id == subject_id,
                Question.subject_id == subject_id,
                eligibility(mode or "full"),
                *question_bank_filters(year, origin),
            )
            .group_by(Topic.id, Topic.name)
            .order_by(Topic.name)
        )
        if mode is None:
            query = query.where(~Topic.slug.startswith("mcq-"))
        if mode == "full":
            query = query.having(
                func.count().filter(Question.type == "mcq") > 0,
                func.count().filter(Question.type != "mcq") > 0,
            )
        return [
            TopicOption(id=topic_id, name=name, available_questions=count)
            for topic_id, name, count in session.execute(query)
        ]


@router.get("/exam/lecture-topics")
def lecture_topics(
    engine: Store,
    user: Actor,
    subject_id: Annotated[int, Query(gt=0)],
) -> list[LectureTopic]:
    with Session(engine) as session:
        rows = session.execute(
            select(Topic.id, Topic.name, Paper.year, func.count(Question.id))
            .select_from(Question)
            .join(Topic)
            .join(Paper)
            .where(
                Topic.subject_id == subject_id,
                Question.subject_id == subject_id,
                Question.source == "past_paper",
                eligibility("mcq"),
            )
            .group_by(Topic.id, Topic.name, Paper.year)
            .order_by(Topic.name, Topic.id, Paper.year.desc())
        )
        topics: dict[int, LectureTopic] = {}
        for topic_id, name, year, count in rows:
            if topic_id not in topics:
                topics[topic_id] = LectureTopic(id=topic_id, name=name, paper_years=[])
            topics[topic_id].paper_years.append(LectureYear(year=year, available_questions=count))
        return list(topics.values())


@router.get("/sessions/{session_id}")
def view_session(session_id: int, engine: Store, user: Actor, now: Clock) -> ExamView:
    with Session(engine) as session, session.begin():
        exam = lock_exam(session, session_id, user.id)
        exam.synchronize(now)
        return exam.public_view(now)


@router.put("/sessions/{session_id}/answers/{question_id}")
def save_answer(
    session_id: int, question_id: int, update: SaveAnswer, engine: Store, user: Actor, now: Clock
) -> ExamView:
    with Session(engine) as session, session.begin():
        exam = lock_exam(session, session_id, user.id)
        exam.synchronize(now)
        exam.save(question_id, update, now)
        return exam.public_view(now)


@router.post("/sessions/{session_id}/advance")
def advance(session_id: int, move: Advance, engine: Store, user: Actor, now: Clock) -> ExamView:
    with Session(engine) as session, session.begin():
        exam = lock_exam(session, session_id, user.id)
        previous = exam.record.current_position
        exam.synchronize(now)
        if move.position is not None or previous == exam.record.current_position:
            exam.advance(move, now)
        return exam.public_view(now)


@router.post("/sessions/{session_id}/submit")
def submit(session_id: int, engine: Store, user: Actor, now: Clock) -> ExamResult:
    with Session(engine) as session, session.begin():
        exam = lock_exam(session, session_id, user.id)
        exam.synchronize(now)
        exam.finish(now)
        return exam.result()


@router.get("/sessions/{session_id}/result")
def result(session_id: int, engine: Store, user: Actor, now: Clock) -> ExamResult:
    with Session(engine) as session, session.begin():
        exam = lock_exam(session, session_id, user.id)
        exam.synchronize(now)
        return exam.result()
class SchemeEntry(BaseModel):
    session: int
    year: int
    start: int


@router.get("/exam/schemes")
def unlocked_schemes(subject_id: int, engine: Store, user: Actor) -> list[SchemeEntry]:
    with Session(engine) as db:
        rows=db.execute(select(ExamSession.id,ExamSession.status,ExamSession.booklet,
            Paper.document_id,Paper.year).join_from(ExamSession,Paper).where(
            ExamSession.user_id==user.id, Paper.subject_id==subject_id
        ).order_by(ExamSession.id))
        blocked=set()
        entries={}
        for sid,status,booklet,doc,year in rows:
            if status=="active":
                blocked.add(doc)
            elif booklet:
                entries[doc]=SchemeEntry(session=sid,year=year,start=booklet["scheme_start"])
        return [entry for doc,entry in entries.items() if doc not in blocked]
