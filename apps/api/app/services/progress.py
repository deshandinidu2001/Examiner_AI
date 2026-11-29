from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Attempt, ExamSession, Topic, TopicProfile


class ProgressAttempt(BaseModel):
    id: int
    session_id: int
    mode: str
    earned: Decimal
    possible: Decimal
    created_at: datetime


class ProgressTopic(BaseModel):
    topic_id: int
    name: str
    awarded: Decimal
    possible: Decimal
    observations: int
    accuracy: float


class Progress(BaseModel):
    attempts: list[ProgressAttempt]
    topics: list[ProgressTopic]


def record_topic(
    session: Session,
    user_id: int,
    topic_id: int | None,
    earned: Decimal,
    possible: Decimal,
) -> None:
    if topic_id is None:
        return
    statement = insert(TopicProfile).values(
        user_id=user_id,
        topic_id=topic_id,
        awarded=earned,
        possible=possible,
        observations=1,
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[TopicProfile.user_id, TopicProfile.topic_id],
            set_={
                "awarded": TopicProfile.awarded + earned,
                "possible": TopicProfile.possible + possible,
                "observations": TopicProfile.observations + 1,
            },
        )
    )


def load_progress(session: Session, user_id: int) -> Progress:
    attempts = session.execute(
        select(Attempt, ExamSession.mode)
        .join_from(Attempt, ExamSession)
        .where(ExamSession.user_id == user_id)
        .order_by(Attempt.created_at.desc(), Attempt.id.desc())
        .limit(20)
    )
    topics = session.execute(
        select(TopicProfile, Topic.name)
        .join_from(TopicProfile, Topic)
        .where(TopicProfile.user_id == user_id)
        .order_by(TopicProfile.awarded / TopicProfile.possible, TopicProfile.topic_id)
        .limit(12)
    )
    return Progress(
        attempts=[
            ProgressAttempt(
                id=row.id,
                session_id=row.session_id,
                mode=mode,
                earned=row.earned_marks,
                possible=row.possible_marks,
                created_at=row.created_at,
            )
            for row, mode in attempts
        ],
        topics=[
            ProgressTopic(
                topic_id=row.topic_id,
                name=name,
                awarded=row.awarded,
                possible=row.possible,
                observations=row.observations,
                accuracy=float(row.awarded / row.possible),
            )
            for row, name in topics
        ],
    )
