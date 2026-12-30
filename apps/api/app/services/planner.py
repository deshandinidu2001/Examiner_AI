from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exam.engine import eligibility
from app.models import (
    Attempt,
    Document,
    ExamSession,
    Lesson,
    LessonQuestion,
    LessonReading,
    Paper,
    Question,
    StudyPlan,
    StudyTask,
    Subject,
)
from app.schemas.planner import PlanCalendar, PlannedTask, PlanPreferences, PlanSchedule, calendar
from app.services.learning import published_lessons
from app.services.readiness import readiness_focus
from app.services.revision import revision_queue, sync_revision
from app.services.weekly import weekly_content


@dataclass(frozen=True)
class Task:
    key: str
    kind: str
    title: str
    href: str
    reason: str
    minutes: int
    priority: int
    earliest: date | None = None
    after: str | None = None


def study_dates(first: date, exam: date, weekdays: Iterable[int]):
    while first < exam:
        if first.weekday() in weekdays:
            yield first
        first += timedelta(days=1)


def allocate(
    tasks: list[Task],
    plan: PlanCalendar,
    taken: dict[date, int],
) -> dict[str, date | None]:
    """Fit priority-ordered tasks into available days, preserving completed capacity."""
    assigned: dict[str, date | None] = {}
    remaining = defaultdict(lambda: plan.preferences.daily_minutes)
    for day, minutes in taken.items():
        remaining[day] -= minutes
    for task in sorted(tasks, key=lambda item: item.priority):
        target = None
        if task.minutes <= plan.preferences.daily_minutes:
            first = max(plan.today, task.earliest or plan.today)
            if task.after and task.after in assigned:
                preceding = assigned[task.after]
                if preceding is None:
                    assigned[task.key] = None
                    continue
                first = max(first, preceding)
            for day in study_dates(first, plan.preferences.exam_date, plan.preferences.weekdays):
                if remaining[day] >= task.minutes:
                    remaining[day] -= task.minutes
                    target = day
                    break
        assigned[task.key] = target
    return assigned


def learner_lessons(db: Session, subjects: set[int]) -> list[tuple[Lesson, str]]:
    query = (
        published_lessons()
        .where(Document.subject_id.in_(subjects))
        .join_from(Document, Subject, Subject.id == Document.subject_id)
        .add_columns(Subject.slug)
        .order_by(Subject.slug)
    )
    return list(db.execute(query))


def reading_blocks(lesson: Lesson, href: str) -> list[Task]:
    pages = lesson.content.get("reading_pages", [])
    key = f"lesson-{lesson.id}"
    if not pages:
        return [Task(key, "lesson", lesson.title, href, "unassessed", 15, 30)]
    blocks: list[Task] = []
    for offset in range(0, len(pages), 5):
        part = pages[offset : offset + 5]
        blocks.append(
            Task(
                key if not offset else f"{key}-p{part[0]}",
                "lesson",
                f"{lesson.title} · PDF {part[0]}–{part[-1]}",
                f"{href}#section-{part[0]}",
                "unassessed",
                max(5, len(part) * 2),
                30,
                after=blocks[-1].key if blocks else None,
            )
        )
    return blocks


def lesson_tasks(
    db: Session,
    owner: int,
    lessons: list[tuple[Lesson, str]],
    completed: set[int],
) -> list[Task]:
    checked = set(
        db.scalars(
            select(ExamSession.lesson_id)
            .join(Attempt)
            .where(
                ExamSession.user_id == owner,
                ExamSession.activity == "lesson",
            )
        )
    )
    pending = [lesson.id for lesson, _ in lessons if lesson.id not in checked]
    counts: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    if pending:
        rows = db.execute(
            select(LessonQuestion.lesson_id, Question.type)
            .join_from(LessonQuestion, Question)
            .join_from(LessonQuestion, Lesson)
            .join_from(Lesson, Document)
            .where(
                LessonQuestion.lesson_id.in_(pending),
                Question.subject_id == Document.subject_id,
                eligibility("full"),
            )
        )
        for key, kind in rows:
            counts[key][0 if kind == "mcq" else 1] += 1
    tasks = []
    focus = readiness_focus(db, owner, {slug for _, slug in lessons})
    for lesson, slug in lessons:
        href = f"/subjects/{slug}/lessons/{lesson.id}"
        blocks = [] if lesson.id in completed else reading_blocks(lesson, href)
        if blocks and (slug, lesson.grade, lesson.chapter) in focus:
            blocks[0] = replace(blocks[0], priority=18, reason="readiness")
        tasks.extend(blocks)
        if lesson.id in counts:
            mcqs, written = counts[lesson.id]
            minutes = min(10, mcqs) * 2 + min(2, written) * 5
            tasks.append(
                Task(
                    f"check-{lesson.id}",
                    "check",
                    lesson.title,
                    href + "#quick-check",
                    "practice",
                    minutes,
                    25 if not blocks else 30,
                    after=blocks[-1].key if blocks else None,
                )
            )
    return tasks


def timed_tasks(db: Session, owner: int, plan: PlanCalendar) -> list[Task]:
    submitted = (
        select(ExamSession.paper_id)
        .where(
            ExamSession.user_id == owner,
            ExamSession.paper_id == Paper.id,
            ExamSession.status.in_(("submitted", "expired")),
        )
        .exists()
    )
    has_questions = (
        select(Question.id)
        .where(
            Question.paper_id == Paper.id,
            eligibility("mcq"),
        )
        .exists()
    )
    query = (
        select(Paper, Subject.slug)
        .join_from(Paper, Subject, Subject.id == Paper.subject_id)
        .where(
            Paper.subject_id.in_(plan.preferences.subject_ids),
            Paper.type == "mcq",
            has_questions,
            ~submitted,
        )
        .order_by(Subject.slug, Paper.year.desc(), Paper.id)
    )
    papers = {}
    for paper, slug in db.execute(query):
        papers.setdefault(slug, paper)
    priority = 15 if plan.days_remaining <= 30 else 50
    return [
        Task(
            f"paper-{paper.id}",
            "paper",
            f"{paper.year}",
            f"/subjects/{slug}/papers/mcq/{paper.year}",
            "timed",
            paper.duration_minutes,
            priority,
        )
        for slug, paper in papers.items()
    ]


def daily_tasks(db: Session, owner: int, plan: PlanCalendar) -> list[Task]:
    queue = revision_queue(db, owner, plan)
    if not queue:
        return []
    earliest = max(queue[0][0].due_on, plan.today)
    batch = [item for item, _, _ in queue if item.due_on <= earliest][:5]
    return [
        Task(
            f"daily-{earliest.isoformat()}-{batch[0].last_attempt_id}-{batch[0].question_id}",
            "daily",
            "",
            "/study-plan/daily",
            "mistake",
            len(batch) * 2,
            5,
            earliest,
        )
    ]


def weekly_tasks(db: Session, owner: int, plan: PlanCalendar) -> list[Task]:
    review, items = weekly_content(db, owner, plan)
    if not items or review.latest_session:
        return []
    week_end = review.week_of + timedelta(days=7)
    first = max(review.week_of, plan.today)
    days = list(
        study_dates(first, min(week_end, plan.preferences.exam_date), plan.preferences.weekdays)
    )
    return [
        Task(
            f"weekly-{review.week_of.isoformat()}",
            "weekly",
            "",
            "/study-plan/weekly",
            "weekly",
            review.mcqs * 2 + review.written * 5,
            20,
            days[-1] if days else plan.today,
        )
    ]


def saved_plan(db: Session, owner: int) -> StudyPlan:
    row = db.scalar(select(StudyPlan).where(StudyPlan.user_id == owner).with_for_update())
    if row is None:
        raise HTTPException(404, "Save your study preferences first.")
    return row


def regenerate(db: Session, owner: int, now: datetime) -> PlanSchedule:
    row = saved_plan(db, owner)
    plan = calendar(PlanPreferences.model_validate(row), now)
    sync_revision(db, owner, plan.preferences)
    lessons = learner_lessons(db, plan.preferences.subject_ids)
    completed = set(
        db.scalars(
            select(LessonReading.lesson_id).where(
                LessonReading.user_id == owner,
                LessonReading.completed_at.is_not(None),
            )
        )
    )
    records = {
        task.key: task for task in db.scalars(select(StudyTask).where(StudyTask.user_id == owner))
    }
    occupied: dict[date, int] = defaultdict(int)
    for task in records.values():
        if task.completed_at is not None and task.scheduled_for:
            occupied[task.scheduled_for] += task.minutes
    tasks = [
        task
        for task in (
            daily_tasks(db, owner, plan)
            + lesson_tasks(db, owner, lessons, completed)
            + timed_tasks(db, owner, plan)
            + weekly_tasks(db, owner, plan)
        )
        if task.key not in records or records[task.key].completed_at is None
    ]
    assigned = allocate(tasks, plan, occupied)
    for key, task in list(records.items()):
        if task.completed_at is None and key not in assigned:
            db.delete(records.pop(key))
    for task in tasks:
        record = records.get(task.key)
        if record is None:
            record = records[task.key] = StudyTask(user_id=owner, key=task.key)
            db.add(record)
        record.kind, record.title, record.href = task.kind, task.title, task.href
        record.reason, record.minutes = task.reason, task.minutes
        record.scheduled_for = assigned[task.key]
    positions = {task.key: i for i, task in enumerate(tasks)}
    return PlanSchedule(
        **plan.model_dump(),
        tasks=[
            PlannedTask.model_validate(record)
            for record in sorted(
                records.values(),
                key=lambda item: (item.scheduled_for or date.max, positions.get(item.key, -1)),
            )
        ],
        lessons_completed=sum(lesson.id in completed for lesson, _ in lessons),
        lessons_available=len(lessons),
    )
