from datetime import datetime
from secrets import token_hex
from unicodedata import normalize

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PositiveInt
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.exam.engine import eligible_questions, lock_exam, start_exam
from app.models import ExamSession, Paper, Subject, TuitionClass, TuitionMembership, User
from app.models.tuition import ClassAssignment, ClassAttempt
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
