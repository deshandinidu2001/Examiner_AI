from datetime import UTC, date, datetime

from app.schemas.planner import PlanPreferences, calendar
from app.services.planner import Task, allocate


def test_local_day_capacity_priority_and_missed_days():
    preferences = PlanPreferences(
        exam_date=date(2026, 12, 23), subject_ids={1}, weekdays={0, 1}, daily_minutes=40,
    )
    # Tuesday locally in Colombo, though still Monday UTC.
    now = datetime(2026, 12, 21, 20, tzinfo=UTC)
    day = date(2026, 12, 22)
    plan = calendar(preferences, now)
    assert (plan.today, plan.study_days, plan.study_minutes) == (day, 1, 40)
    tasks = [
        Task("read", "lesson", "Read", "/lesson", "unassessed", 15, 30),
        Task("paper", "paper", "Paper", "/paper", "timed", 60, 15),
        Task("weak", "daily", "Review", "/study-plan", "mistake", 20, 10),
    ]
    assert allocate(tasks, plan, {day: 10}) == {"weak": day, "paper": None, "read": None}
    assert allocate(tasks, plan, {day: 10}) == allocate(tasks, plan, {day: 10})
    assert all(value is None for value in allocate(
        tasks, calendar(preferences, datetime(2026, 12, 23, tzinfo=UTC)), {}
    ).values())


def test_review_spacing_respects_nonstudy_days():
    from app.services.revision import next_review

    friday = date(2026, 12, 18)
    weekdays = {0, 2, 4}
    assert next_review(friday, 0, weekdays) == date(2026, 12, 21)
    assert next_review(friday, 1, weekdays) == date(2026, 12, 21)
    assert next_review(friday, 2, weekdays) == date(2026, 12, 25)
    assert next_review(friday, 1, weekdays, (4, 8)) == date(2026, 12, 23)


def test_weekly_review_interleaves_lessons_and_deduplicates():
    from app.models import Question
    from app.services.weekly import mix_questions

    one, two, three = [Question(id=key, type="mcq") for key in range(1, 4)]
    writing = Question(id=4, type="structured")
    assert mix_questions([[one, two], [one, three, writing]]) == [one, three, two, writing]
    assert mix_questions([[], []]) == []
