from secrets import token_hex
from unicodedata import normalize

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Subject, TuitionClass, TuitionMembership, User
from app.routers.exam import Actor, Clock, Store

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
