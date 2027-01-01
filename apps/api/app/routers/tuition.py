from datetime import datetime
from secrets import token_hex
from unicodedata import normalize

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PositiveInt
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.exam.engine import eligible_questions, lock_exam, start_exam
from app.grading.essay import EssayGrade
from app.models import (
    Attempt,
    ExamSession,
    Grade,
    Paper,
    Question,
    SessionAnswer,
    Subject,
    TuitionClass,
    TuitionMembership,
    User,
)
from app.models.tuition import ClassAssignment, ClassAttempt, ClassHomework, HomeworkAnswer
from app.routers.exam import Actor, Clock, Schedule, Store
from app.schemas.exam import ExamView, Setup

router = APIRouter(prefix="/tuition", tags=["tuition"])


class ClassForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    subject_id: PositiveInt


class ClassCard(BaseModel):
    id: int
    title: str
    subject_id: int
    members: int
    join_code: str | None = None


class CodeChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class JoinClass(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(pattern=r"^[0-9a-fA-F]{12}$")


def require_role(user: User, role: str) -> None:
    if user.role != role:
        raise HTTPException(403, "This action is unavailable for your account.")


def owned_class(db: Session, key: int, user: User) -> TuitionClass:
    require_role(user, "teacher")
    row = db.scalar(select(TuitionClass).where(
        TuitionClass.id == key, TuitionClass.teacher_id == user.id,
    ).with_for_update())
    if row is None:
        raise HTTPException(404, "Class unavailable.")
    return row


def render_class(db: Session, room: TuitionClass, teacher: bool) -> ClassCard:
    count = db.scalar(select(func.count()).select_from(TuitionMembership).where(
        TuitionMembership.class_id == room.id, TuitionMembership.left_at.is_(None),
    ))
    return ClassCard(id=room.id, title=room.title, subject_id=room.subject_id,
                     members=count or 0, join_code=room.join_code if teacher else None)


@router.get("/classes")
def classes(engine: Store, user: Actor) -> list[ClassCard]:
    teacher = user.role == "teacher"
    with Session(engine) as db:
        query = select(TuitionClass).order_by(TuitionClass.id.desc())
        if teacher:
            query = query.where(TuitionClass.teacher_id == user.id)
        else:
            require_role(user, "student")
            query = query.join(TuitionMembership).where(
                TuitionMembership.student_id == user.id, TuitionMembership.left_at.is_(None),
            )
        return [render_class(db, room, teacher) for room in db.scalars(query)]


@router.post("/classes", status_code=201)
def create_class(change: ClassForm, engine: Store, user: Actor) -> ClassCard:
    require_role(user, "teacher")
    with Session(engine) as db, db.begin():
        if db.get(Subject, change.subject_id) is None:
            raise HTTPException(422, "Choose a registered subject.")
        row = TuitionClass(teacher_id=user.id, subject_id=change.subject_id,
                           title=normalize("NFC", change.title), join_code=token_hex(6).upper())
        db.add(row)
        db.flush()
        return render_class(db, row, True)


@router.put("/classes/{class_id}/code")
def class_code(class_id: int, change: CodeChange, engine: Store, user: Actor) -> ClassCard:
    with Session(engine) as db, db.begin():
        room = owned_class(db, class_id, user)
        room.join_code = token_hex(6).upper() if change.enabled else None
        return render_class(db, room, True)


@router.post("/join")
def join_class(change: JoinClass, engine: Store, user: Actor) -> ClassCard:
    require_role(user, "student")
    with Session(engine) as db, db.begin():
        room = db.scalar(select(TuitionClass).where(
            TuitionClass.join_code == change.code.upper(),
        ).with_for_update())
        if room is None:
            raise HTTPException(404, "That class code is unavailable.")
        db.execute(insert(TuitionMembership).values(class_id=room.id, student_id=user.id)
                   .on_conflict_do_update(index_elements=["class_id", "student_id"],
                                          set_={"left_at": None}))
        return render_class(db, room, False)


@router.post("/classes/{class_id}/leave", status_code=204)
def leave_class(class_id: int, engine: Store, user: Actor, now: Clock) -> None:
    require_role(user, "student")
    with Session(engine) as db, db.begin():
        member = db.get(TuitionMembership, (class_id, user.id), with_for_update=True)
        if member and member.left_at is None:
            member.left_at = now


class AssignmentForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    paper_id: PositiveInt
    due_at: AwareDatetime


class AssignmentCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    due_at: datetime
    session_id: int | None = None
    status: str | None = None


def membership(db: Session, class_id: int, user: User) -> TuitionMembership:
    require_role(user, "student")
    member = db.get(TuitionMembership, (class_id, user.id), with_for_update=True)
    if not member or member.left_at is not None:
        raise HTTPException(404, "Class unavailable.")
    return member


def owned_assignment(db: Session, class_id: int, key: int, user: User) -> ClassAssignment:
    owned_class(db, class_id, user)
    assignment = db.get(ClassAssignment, key)
    if assignment is None or assignment.class_id != class_id:
        raise HTTPException(404, "Assignment unavailable.")
    return assignment


@router.get("/classes/{class_id}/assignments")
def assignments(class_id: int, engine: Store, user: Actor) -> list[AssignmentCard]:
    with Session(engine) as db:
        if user.role == "teacher":
            owned_class(db, class_id, user)
        else:
            membership(db, class_id, user)
        rows = db.execute(
            select(ClassAssignment, ExamSession.id, ExamSession.status)
            .outerjoin(ClassAttempt, (ClassAttempt.assignment_id == ClassAssignment.id)
                       & (ClassAttempt.student_id == user.id))
            .outerjoin(ExamSession, ExamSession.id == ClassAttempt.session_id)
            .where(ClassAssignment.class_id == class_id)
            .order_by(ClassAssignment.due_at, ClassAssignment.id)
        )
        return [AssignmentCard.model_validate(task).model_copy(update={"session_id": sid,
                                                                       "status": status})
                for task, sid, status in rows]


@router.post("/classes/{class_id}/assignments", status_code=201)
def assign_paper(
    class_id: int, change: AssignmentForm, engine: Store, user: Actor, now: Clock,
) -> AssignmentCard:
    with Session(engine) as db, db.begin():
        room = owned_class(db, class_id, user)
        paper = db.get(Paper, change.paper_id)
        if not paper or paper.subject_id != room.subject_id:
            raise HTTPException(422, "Choose a paper for this class subject.")
        if change.due_at <= now:
            raise HTTPException(422, "The due date must be in the future.")
        eligible_questions(db, Setup(mode=paper.type, paper_id=paper.id))
        task = ClassAssignment(class_id=class_id, paper_id=paper.id,
                               title=normalize("NFC", change.title), due_at=change.due_at)
        db.add(task)
        db.flush()
        return AssignmentCard.model_validate(task)


@router.post("/classes/{class_id}/assignments/{key}/start")
def start_assignment(
    class_id: int, key: int, engine: Store, user: Actor, now: Clock,
    background: BackgroundTasks, queue: Schedule,
) -> ExamView:
    with Session(engine) as db, db.begin():
        membership(db, class_id, user)
        task = db.get(ClassAssignment, key)
        if not task or task.class_id != class_id:
            raise HTTPException(404, "Assignment unavailable.")
        previous = db.get(ClassAttempt, (key, user.id))
        if previous:
            exam = lock_exam(db, previous.session_id, user.id)
            exam.synchronize(now)
            return exam.public_view(now)
        if task.due_at <= now:
            raise HTTPException(409, "This assignment is past its due date.")
        paper = db.get(Paper, task.paper_id)
        exam = start_exam(db, user.id, Setup(mode=paper.type, paper_id=paper.id), now)
        db.add(ClassAttempt(assignment_id=key, student_id=user.id, session_id=exam.record.id))
        view = exam.public_view(now)
    background.add_task(queue, view.id, view.deadline_at)
    return view


class ClassMistake(BaseModel):
    question_id: int
    position: int
    number: int
    part: str
    title: str
    missed: int = 0
    reviewed: int = 0


class ClassReport(BaseModel):
    enrolled: int
    started: int
    submitted: int
    mistakes: list[ClassMistake]


def assignment_report(db: Session, task: ClassAssignment) -> ClassReport:
    eligible = select(TuitionMembership.student_id).where(
        TuitionMembership.class_id == task.class_id, TuitionMembership.left_at.is_(None),
    )
    sessions = select(ClassAttempt.session_id).where(
        ClassAttempt.assignment_id == task.id, ClassAttempt.student_id.in_(eligible),
    )
    status = db.execute(select(ExamSession.status, func.count()).where(
        ExamSession.id.in_(sessions),
    ).group_by(ExamSession.status)).all()
    rows = db.execute(
        select(Grade, Question).join_from(Grade, Attempt).join_from(Grade, SessionAnswer)
        .join_from(SessionAnswer, Question).where(Attempt.session_id.in_(sessions)),
    )
    collected: dict[tuple[int, int], ClassMistake] = {}
    for grade, question in rows:
        if question.type == "mcq":
            points = [(0, question.text, grade.awarded_marks < grade.possible_marks)]
        elif graded := (grade.feedback or {}).get("essay"):
            points = [(point.position, point.text, point.awarded < point.possible)
                      for point in EssayGrade.model_validate(graded).points]
        else:
            continue
        for position, title, missed in points:
            key = (question.id, position)
            if key not in collected:
                collected[key] = ClassMistake(question_id=question.id, number=question.number,
                                               part=question.part, position=position, title=title)
            collected[key].reviewed += 1
            collected[key].missed += int(missed)
    mistakes = sorted((point for point in collected.values() if point.missed),
                      key=lambda p: (-p.missed, p.number, p.part, p.position))
    return ClassReport(
        enrolled=db.scalar(select(func.count()).select_from(eligible.subquery())) or 0,
        started=sum(count for _, count in status),
        submitted=sum(count for state, count in status if state in {"submitted", "expired"}),
        mistakes=mistakes[:30],
    )


@router.get("/classes/{class_id}/assignments/{key}/report")
def class_results(class_id: int, key: int, engine: Store, user: Actor) -> ClassReport:
    with Session(engine) as db:
        return assignment_report(db, owned_assignment(db, class_id, key, user))


class HomeworkForm(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question_id: PositiveInt
    position: int = Field(ge=0, le=100)
    instruction: str = Field(min_length=1, max_length=1600)
    due_at: AwareDatetime


class HomeworkCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    focus: str
    instruction: str
    due_at: datetime
    answer: str | None = None


@router.post("/classes/{class_id}/assignments/{key}/homework", status_code=201)
def set_homework(
    class_id: int, key: int, change: HomeworkForm, engine: Store, user: Actor, now: Clock,
) -> HomeworkCard:
    with Session(engine) as db, db.begin():
        task = owned_assignment(db, class_id, key, user)
        selected = (change.question_id, change.position)
        point = next((item for item in assignment_report(db, task).mistakes
                      if (item.question_id, item.position) == selected), None)
        if point is None or change.due_at <= now:
            raise HTTPException(422, "Choose a missed point and a future due date.")
        row = db.scalars(select(ClassHomework).where(
            ClassHomework.assignment_id == key, ClassHomework.question_id == point.question_id,
            ClassHomework.position == point.position,
        )).one_or_none()
        if row:
            raise HTTPException(409, "This marking point already has a homework task.")
        row = ClassHomework(assignment_id=key, question_id=point.question_id,
                            position=point.position, focus=point.title, due_at=change.due_at,
                            instruction=normalize("NFC", change.instruction))
        db.add(row)
        db.flush()
        return HomeworkCard.model_validate(row)


@router.get("/classes/{class_id}/homework")
def list_homework(class_id: int, engine: Store, user: Actor) -> list[HomeworkCard]:
    with Session(engine) as db:
        if user.role == "teacher":
            owned_class(db, class_id, user)
        else:
            membership(db, class_id, user)
        query = select(ClassHomework, HomeworkAnswer.answer).join(ClassAssignment).outerjoin(
            HomeworkAnswer, (HomeworkAnswer.homework_id == ClassHomework.id)
            & (HomeworkAnswer.student_id == user.id),
        ).where(ClassAssignment.class_id == class_id).order_by(ClassHomework.due_at)
        return [HomeworkCard.model_validate(task).model_copy(update={"answer": answer})
                for task, answer in db.execute(query)]


class HomeworkSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    answer: str = Field(min_length=1, max_length=8000)


@router.post("/classes/{class_id}/homework/{key}", status_code=204)
def save_homework(
    class_id: int, key: int, change: HomeworkSubmission, engine: Store, user: Actor, now: Clock,
) -> None:
    with Session(engine) as db, db.begin():
        membership(db, class_id, user)
        task = db.scalar(select(ClassHomework).join(ClassAssignment).where(
            ClassHomework.id == key, ClassAssignment.class_id == class_id,
        ))
        if task is None or task.due_at <= now:
            raise HTTPException(404, "Homework is unavailable or past its due date.")
        answer = normalize("NFC", change.answer)
        db.execute(insert(HomeworkAnswer).values(homework_id=key, student_id=user.id, answer=answer)
                   .on_conflict_do_update(index_elements=["homework_id", "student_id"],
                                          set_={"answer": answer}))
