from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator

Weekday = Literal[0, 1, 2, 3, 4, 5, 6]


class PlanPreferences(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    exam_date: date
    subject_ids: set[PositiveInt] = Field(min_length=1)
    weekdays: set[Weekday] = Field(min_length=1)
    daily_minutes: int = Field(ge=10, le=720)
    timezone: str = Field(default="Asia/Colombo", min_length=1, max_length=80)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Choose a valid IANA time zone.") from None
        return value


class PlanCalendar(BaseModel):
    preferences: PlanPreferences
    today: date
    days_remaining: int
    study_days: int
    study_minutes: int


def calendar(preferences: PlanPreferences, now: datetime) -> PlanCalendar:
    today = now.astimezone(ZoneInfo(preferences.timezone)).date()
    remaining = max(0, (preferences.exam_date - today).days)
    weeks, extra = divmod(remaining, 7)
    study_days = weeks * len(preferences.weekdays) + sum(
        (today.weekday() + day) % 7 in preferences.weekdays for day in range(extra)
    )
    return PlanCalendar(
        preferences=preferences, today=today, days_remaining=remaining,
        study_days=study_days, study_minutes=study_days * preferences.daily_minutes,
    )


class PlannedTask(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    kind: str
    title: str
    href: str
    reason: str
    minutes: int
    scheduled_for: date | None
    completed_at: datetime | None


class PlanSchedule(PlanCalendar):
    tasks: list[PlannedTask]
    lessons_completed: int
    lessons_available: int


class DueQuestion(BaseModel):
    id: int
    title: str
    subject: str
    note_path: str | None = None
    due_on: date
    streak: int


class WeeklyReview(BaseModel):
    week_of: date
    lessons: list[str]
    mcqs: int
    written: int
    latest_session: int | None
