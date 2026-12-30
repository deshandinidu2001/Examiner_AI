from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.exam.engine import timer_settings
from app.grading.essay import EssayGrader
from app.grading.review import TextbookReview
from app.main import app
from app.models import Document, McqOption, Paper, Question, RubricPoint, Subject, Topic, User
from app.routers.exam import scheduler, utc_now
from app.routers.grading import grading_service
from app.schemas.exam import Setup
from app.services.auth import auth_engine, current_user

START = datetime(2026, 10, 1, tzinfo=UTC)


@pytest.mark.integration
def test_booklet_review_with_optional_questions_and_no_transcribed_rubric(
    exam_context, postgres_engine: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    client, papers, clock = exam_context
    monkeypatch.chdir(tmp_path)
    with Session(postgres_engine) as db, db.begin():
        paper = db.get(Paper, papers["essay"])
        original = db.get(Document, paper.document_id)
        scheme = Document(subject_id=paper.subject_id, type="scheme", year=paper.year)
        db.add(scheme)
        folder = tmp_path / "science"
        folder.mkdir()
        for doc in (original, scheme):
            path = folder / f"{doc.type}.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((20, 20), doc.type)
                pdf.save(path)
            doc.path = path.relative_to(tmp_path).as_posix()
            doc.status = "extracted"
            doc.sha256 = sha256(path.read_bytes()).hexdigest()
        db.flush()
        paper.scheme_document_id = scheme.id
        paper.expected_question_count = 9
        for point in db.scalars(select(RubricPoint)):
            db.delete(point)
    options = client.get("/exam/papers").json()
    assert any(p["booklet"] and p["available_questions"] == 9 for p in options)
    setup = {"mode": "essay", "paper_id": papers["essay"], "booklet": True}
    exam = client.post("/sessions", json=setup).json()
    assert exam["questions"] == [] and exam["booklet"]["count"] == 9
    path = f"/sessions/{exam['id']}/booklet"
    assert client.get(path + "/scheme").status_code == 409
    script = {"type": "doc", "content": [{"type": "paragraph", "content": [
        {"type": "text", "text": "4. ජලය", "marks": [{"type": "bold"}]},
    ]}]}
    assert client.put(path, json=script).status_code == 200
    assert client.get(path).json() == script
    invalid = {"type": "image", "attrs": {"src": "https://example.org/remote.jpg"}}
    assert client.put(path, json={"type": "doc", "content": [invalid]}).status_code == 422
    assert client.post(f"/sessions/{exam['id']}/submit").json()["questions"] == []
    assert client.put(path, json=script).status_code == 409
    assert client.get(path + "/scheme").content == (folder / "scheme.pdf").read_bytes()
    address = f"/exam/schemes?subject_id={options[0]['subject_id']}"
    assert client.get(address).json()[0]["session"] == exam["id"]
    calls = []

    class FakeLLM:
        def request(self, system, text, schema, *, max_output, jpeg):
            assert "4. ජලය" in text and "Singlish" in system
            assert [label for label, _ in jpeg] == ["Question paper PDF 1", "Scheme PDF 1"]
            calls.append(True)
            return schema.model_validate({"questions": [{
                "number": 4, "scheme_page": 2 if len(calls) == 1 else 1, "awarded": 2,
                "possible": 3, "feedback": "Add another example.",
            }], "note": "One answer"})

    monkeypatch.setattr("app.routers.booklet.gemini_gateway", lambda name: FakeLLM())
    review = path + "/review?model=gemini-3.5-flash-lite"
    result = client.post(review).json()
    assert result["earned_marks"] == "2.00" and result["possible_marks"] == "3.00"
    assert client.post(review).json() == result and len(calls) == 2
    full = client.post("/sessions", json={
        **setup, "mode": "full", "paper_id": papers["mcq"],
    }).json()
    base = f"/sessions/{full['id']}"
    assert len(full["questions"]) == 3
    assert client.post(base + "/advance", json={"position": 4}).json()["current_position"] == 4
    assert client.put(base + "/booklet", json=script).status_code == 200
    clock[0] += timedelta(minutes=21)
    assert client.get(base).json()["status"] == "expired"
    assert client.get(base + "/result").json()["possible_marks"] == "3.00"
    app.dependency_overrides[current_user] = lambda: User(id=999)
    assert client.get(path).status_code == 404
    assert client.get(path + "/scheme").status_code == 404


def test_custom_question_time_must_fit_and_meet_minimum() -> None:
    options = Setup(
        paper_id=1, timer_mode="per_question", total_seconds=45, per_question_seconds=30
    )
    with pytest.raises(HTTPException):
        timer_settings(options, 2, 1)
    essay = Setup(paper_id=1, mode="essay", timer_mode="per_question", total_seconds=150)
    assert timer_settings(essay, 1, 1) == (150, 150, "warn_only")
    with pytest.raises(HTTPException):
        timer_settings(essay, 2, 1)


@pytest.fixture
def exam_context(postgres_engine: Engine, migration_config: Config):
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with Session(postgres_engine) as session, session.begin():
        subject = session.scalar(select(Subject.id).where(Subject.slug == "science"))
        document = Document(
            subject_id=subject,
            type="paper",
            path="synthetic exam",
            year=2025,
            sha256="a" * 64,
        )
        user = User(email="exam-fixture@example.org", password_hash="unused")
        topic = Topic(subject_id=subject, slug="water", name="ජලය", language="si")
        session.add_all([document, user, topic])
        session.flush()
        papers = [
            Paper(
                subject_id=subject,
                document_id=document.id,
                year=2025,
                type=kind,
                duration_minutes=10,
                total_marks=Decimal(4),
            )
            for kind in ("mcq", "essay")
        ]
        session.add_all(papers)
        session.flush()
        for paper in papers:
            for number in range(1, 4):
                question = Question(
                    paper_id=paper.id,
                    subject_id=subject,
                    topic_id=topic.id,
                    type=paper.type,
                    number=number,
                    marks=Decimal(1),
                    source_pdf_page=2 if paper.type == "essay" else 1,
                    language="si",
                    text="ශ්‍රී ලංකාවේ ජලය ගැන සඳහන් කරන්න.",
                )
                session.add(question)
                session.flush()
                if paper.type == "mcq":
                    for position in range(1, 5):
                        session.add(
                            McqOption(
                                question_id=question.id,
                                position=position,
                                label=str(position),
                                text=f"මුල් පිළිතුර {position}",
                                is_correct=position == 1,
                            )
                        )
                else:
                    session.add(
                        RubricPoint(
                            question_id=question.id, position=1, text="වැසි ජලය", marks=Decimal(1)
                        )
                    )
        user_id = user.id
        paper_ids = {paper.type: paper.id for paper in papers}
    clock = [START]

    async def fake_queue(session_id: int, deadline: datetime) -> None:
        assert deadline > START and session_id > 0

    dependencies = {
        auth_engine: lambda: postgres_engine,
        current_user: lambda: User(id=user_id),
        scheduler: lambda: fake_queue,
        utc_now: lambda: clock[0],
    }
    app.dependency_overrides.update(dependencies)
    try:
        with TestClient(app) as client:
            yield client, paper_ids, clock
    finally:
        for dependency in dependencies:
            del app.dependency_overrides[dependency]


@pytest.mark.integration
def test_resume_prefers_owned_open_session_and_skips_expired_or_submitted(exam_context) -> None:
    client, papers, clock = exam_context
    assert client.get("/exam/resume").json() is None
    setup = {"paper_id": papers["mcq"], "total_seconds": 60}
    first = client.post("/sessions", json=setup).json()["id"]
    second = client.post("/sessions", json=setup).json()["id"]
    assert client.get("/exam/resume?subject_id=999999").json() is None
    summary = client.get("/exam/resume").json()
    assert summary["id"] == second and summary["remaining_seconds"] == 60
    assert summary["year"] == 2025 and summary["mode"] == "mcq"
    assert client.get(f"/exam/resume?preferred={first}").json()["id"] == first
    assert client.post(f"/sessions/{second}/submit").status_code == 200
    assert client.get("/exam/resume").json()["id"] == first
    clock[0] += timedelta(seconds=60)
    assert client.get("/exam/resume").json() is None
    clock[0] = START
    app.dependency_overrides[current_user] = lambda: User(id=999)
    assert client.get(f"/exam/resume?preferred={first}").json() is None


@pytest.mark.integration
def test_total_timer_resume_free_navigation_and_reject_late_save(exam_context) -> None:
    client, papers, clock = exam_context
    created = client.post("/sessions", json={"paper_id": papers["mcq"], "total_seconds": 60})
    assert created.status_code == 201
    exam = created.json()
    sid = exam["id"]
    first = exam["questions"][0]
    path = f"/sessions/{sid}"
    answer = f"{path}/answers/{first['id']}"
    clock[0] = START + timedelta(seconds=12)
    saved = client.put(answer, json={"option_id": first["options"][0]["id"], "flagged": True})
    assert saved.status_code == 200
    assert client.post(f"{path}/advance", json={"position": 3}).status_code == 200
    resume = client.get(path).json()
    assert resume["current_position"] == 3
    assert resume["questions"][0]["time_spent"] == 12
    assert resume["questions"][0]["flagged"]
    assert client.post(f"{path}/advance", json={"position": 1}).status_code == 200
    clock[0] = START + timedelta(seconds=64)
    assert client.put(answer, json={"flagged": False}).status_code == 200
    clock[0] = START + timedelta(seconds=66)
    assert client.put(answer, json={"option_id": None}).status_code == 409
    result = client.get(f"{path}/result").json()
    assert result["earned_marks"] == "1.00"
    assert result["possible_marks"] == "3.00"
    assert result["topics"][0]["possible"] == "3.00"
    assert result["topics"][0]["awarded"] == "1.00"
    assert client.post(f"{path}/submit").json()["attempt_id"] == result["attempt_id"]
    history = client.get(f"/progress/{result['subject_id']}").json()
    assert len(history[str(result["attempt_id"])]["items"]) == 3
    assert not client.get("/progress/999999").json()
    assert not client.get(f"/progress/{result['subject_id']}?before={result['attempt_id']}").json()
    progress = client.get("/progress").json()
    assert len(progress["attempts"]) == 1
    assert progress["topics"][0]["observations"] == 3
    assert progress["topics"][0]["accuracy"] == pytest.approx(1 / 3)


@pytest.mark.integration
def test_per_question_lock_advances_after_two_second_grace(exam_context) -> None:
    client, papers, clock = exam_context
    exam = client.post(
        "/sessions",
        json={
            "paper_id": papers["mcq"],
            "timer_mode": "per_question",
            "total_seconds": 90,
            "per_question_seconds": 20,
        },
    ).json()
    path = f"/sessions/{exam['id']}"
    first, second = exam["questions"][:2]
    assert second["text"] is None and not second["options"]
    clock[0] = START + timedelta(seconds=21)
    answer = f"{path}/answers/{first['id']}"
    assert client.put(answer, json={"option_id": first["options"][0]["id"]}).status_code == 200
    clock[0] = START + timedelta(seconds=24)
    assert client.put(answer, json={"flagged": True}).status_code == 409
    resumed = client.get(path).json()
    assert resumed["current_position"] == 2
    assert resumed["questions"][0]["locked"]
    assert resumed["questions"][1]["question_deadline_at"] == "2026-10-01T00:00:42Z"
    assert client.post(f"{path}/advance", json={"position": 1}).status_code == 409
    clock[0] = START + timedelta(seconds=69)
    assert client.get("/exam/resume").json() is None
    assert client.get(path).json()["status"] == "expired"
    assert client.get(f"{path}/result").json()["earned_marks"] == "1.00"


@pytest.mark.integration
def test_warn_only_preserves_sinhala_answer_and_allows_navigation(exam_context) -> None:
    client, papers, clock = exam_context
    exam = client.post(
        "/sessions",
        json={
            "paper_id": papers["essay"],
            "mode": "essay",
            "timer_mode": "per_question",
            "total_seconds": 600,
            "per_question_seconds": 120,
        },
    ).json()
    path = f"/sessions/{exam['id']}"
    clock[0] = START + timedelta(seconds=125)
    text = "ශ්\u200dරී ලංකාවේ වැසි ජලය. cafe\u0301"
    result = client.put(f"{path}/answers/{exam['questions'][0]['id']}", json={"answer_text": text})
    assert result.status_code == 200
    assert result.json()["question_warning"]
    assert result.json()["questions"][0]["answer_text"] == "ශ්\u200dරී ලංකාවේ වැසි ජලය. café"
    assert client.post(f"{path}/advance", json={"position": 2}).status_code == 200
    assert client.post(f"{path}/advance", json={"position": 1}).status_code == 200
    assert client.post(f"{path}/submit").json()["pending"]


@pytest.mark.integration
def test_full_paper_uses_mcqs_before_essays(exam_context) -> None:
    client, papers, clock = exam_context
    supplied = client.get("/exam/papers").json()
    assert len(supplied) == 2 and all(paper["available_questions"] == 3 for paper in supplied)
    exam = client.post(
        "/sessions",
        json={
            "paper_id": papers["mcq"],
            "mode": "full",
            "question_count": 4,
        },
    )
    assert exam.status_code == 201
    assert [item["type"] for item in exam.json()["questions"]] == ["mcq", "mcq", "mcq", "essay"]
    assert exam.json()["deadline_at"] == "2026-10-01T00:20:00Z"


@pytest.mark.integration
def test_missed_mcq_review_requires_submission_and_uses_stored_key(
    exam_context, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lookups = []

    class Service:
        llm = object()

        def with_model(self, model):
            return self

    def locate(service, subject, stem, accepted, language):
        lookups.append(subject)
        assert subject == "science"
        assert accepted == ["මුල් පිළිතුර 1"]
        assert language == "si"
        return TextbookReview(
            document_id=20, book="Original textbook", chapter="Water", section="Collection",
            pdf_page=7, printed_page="5", quote="මුල් පිළිතුර 1", topic="වැසි ජලය", match="topic",
        )

    monkeypatch.setattr("app.routers.grading.study_service", Service)
    monkeypatch.setattr("app.routers.grading.locate_mcq_topic", locate)
    client, papers, _ = exam_context
    record = client.post("/sessions", json={"paper_id": papers["mcq"], "question_count": 1}).json()
    question = record["questions"][0]
    path = f"/sessions/{record['id']}"
    review = f"{path}/review/{question['id']}?model=local&language=si"
    assert client.get(review).status_code == 409
    client.put(f"{path}/answers/{question['id']}", json={"option_id": question["options"][1]["id"]})
    assert client.post(f"{path}/submit").status_code == 200
    quick = client.get(review + "&include_textbook=false")
    assert quick.status_code == 200
    assert quick.json()["location"] is None
    assert quick.json()["correct_options"] == [question["options"][0]]
    assert quick.json()["paper"]["pdf_page"] == 1
    assert not lookups
    response = client.get(review)
    assert response.status_code == 200
    assert response.json()["correct_options"] == [question["options"][0]]
    assert response.json()["paper"]["pdf_page"] == 1
    assert response.json()["location"]["pdf_page"] == 7
    assert response.json()["location"]["section"] == "Collection"
    assert response.json()["topic"] == "වැසි ජලය"
    assert lookups == ["science"]
    assert client.get(f"{path}/review/99999").status_code == 404


@pytest.mark.integration
def test_topic_practice_preserves_the_original_question_and_key(
    exam_context, postgres_engine: Engine, monkeypatch, tmp_path,
) -> None:
    client, papers, _ = exam_context
    with Session(postgres_engine) as db, db.begin():
        original = db.scalar(select(Question).where(
            Question.paper_id == papers["mcq"], Question.number == 2,
        ))
        assert original
        topic = Topic(subject_id=original.subject_id, slug="mcq-water", name="Water", language="en")
        db.add(topic)
        db.flush()
        original.topic_id = topic.id
        original.source_pdf_page = 3
        subject_id, topic_id, question_id = original.subject_id, topic.id, original.id

    focus_file = tmp_path / "mcq-focus.json"
    focus_file.write_text(
        '{"' + "a" * 64 + '":{"3":{"2":[{"left":50,"top":220,"right":950,"bottom":410}]}}}',
        encoding="utf-8",
    )
    monkeypatch.setattr("app.exam.paper_focus.FOCUS_FILE", focus_file)

    topics_path = f"/exam/topics?subject_id={subject_id}"
    topics = client.get(topics_path + "&mode=mcq&year=2025&origin=past_paper").json()
    assert next(item for item in topics if item["id"] == topic_id)["available_questions"] == 1
    for filters in ("&mode=essay", "&mode=mcq&year=2024", "&mode=mcq&origin=generated", ""):
        assert topic_id not in {item["id"] for item in client.get(topics_path + filters).json()}

    exam = client.post("/sessions", json={
        "mode": "mcq", "source": "topic", "subject_id": subject_id, "topic_id": topic_id,
        "year": 2025, "question_source": "past_paper", "question_count": 1,
    }).json()
    question, = exam["questions"]
    assert (question["id"], question["number"], question["position"]) == (question_id, 2, 1)
    assert (question["source_year"], question["source_pdf_page"], question["topic_name"]) == (
        2025, 3, "Water",
    )
    assert question["source_document_id"]
    assert question["source_regions"] == [{"left": 50, "top": 220, "right": 950, "bottom": 410}]
    assert [option["position"] for option in question["options"]] == [1, 2, 3, 4]
    path = f"/sessions/{exam['id']}"
    client.put(f"{path}/answers/{question_id}", json={"option_id": question["options"][0]["id"]})
    assert client.post(f"{path}/submit").json()["earned_marks"] == "1.00"


@pytest.mark.integration
def test_lecture_mcqs_include_all_keyed_questions_from_checked_years(
    exam_context, postgres_engine: Engine,
) -> None:
    client, papers, _ = exam_context
    with Session(postgres_engine) as db, db.begin():
        original = db.scalar(select(Question).where(Question.paper_id == papers["mcq"]))
        assert original and original.topic_id
        subject_id, topic_id = original.subject_id, original.topic_id
        document = Document(
            subject_id=subject_id, type="paper", path="synthetic 2024 exam", year=2024,
            sha256="b" * 64,
        )
        db.add(document)
        db.flush()
        paper = Paper(
            subject_id=subject_id, document_id=document.id, year=2024,
            type="mcq", duration_minutes=10, total_marks=Decimal(2),
        )
        db.add(paper)
        db.flush()
        earlier = Question(
            paper_id=paper.id, subject_id=subject_id, topic_id=topic_id, type="mcq",
            number=7, marks=Decimal(1), source_pdf_page=2, language="si", text="ජලය",
        )
        db.add(earlier)
        db.flush()
        db.add_all([
            McqOption(
                question_id=earlier.id, position=i, label=str(i), text=str(i), is_correct=i == 2,
            )
            for i in (1, 2)
        ])
        earlier_id = earlier.id
        document_id = document.id

    response = client.get(f"/exam/lecture-topics?subject_id={subject_id}")
    assert response.json() == [{"id": topic_id, "name": "ජලය", "paper_years": [
        {"year": 2025, "available_questions": 3}, {"year": 2024, "available_questions": 1},
    ]}]
    setup = {"mode": "mcq", "source": "lecture", "subject_id": subject_id, "topic_id": topic_id}
    combined = client.post("/sessions", json={**setup, "years": [2024, 2025]})
    assert combined.status_code == 201
    assert [question["source_year"] for question in combined.json()["questions"]] == [
        2025, 2025, 2025, 2024,
    ]
    older = client.post("/sessions", json={**setup, "years": [2024]})
    assert older.status_code == 201
    question, = older.json()["questions"]
    assert (question["id"], question["number"], question["source_pdf_page"]) == (earlier_id, 7, 2)
    assert question["source_document_id"] == document_id
    assert client.post("/sessions", json={**setup, "years": []}).status_code == 422


@pytest.mark.integration
def test_evidence_feedback_is_saved_once_for_a_submitted_essay(exam_context) -> None:
    client, papers, _ = exam_context
    text = "ශ්‍රී ලංකාවේ වැසි ජලය බඳුනක රැස් කරයි."

    class FakeLLM:
        def request(self, system, prompt, schema, *, max_output):
            return schema.model_validate(
                {"points": [{"position": 1, "met": True, "evidence": "වැසි ජලය බඳුනක රැස් කරයි"}]}
            )

    app.dependency_overrides[grading_service] = lambda: EssayGrader(FakeLLM())
    try:
        record = client.post(
            "/sessions",
            json={
                "paper_id": papers["essay"],
                "mode": "essay",
                "question_count": 1,
            },
        ).json()
        assert record["questions"][0]["source_document_id"] == record["paper"]["document_id"]
        assert record["questions"][0]["source_pdf_page"] == 2
        path = f"/sessions/{record['id']}"
        response = client.put(
            f"{path}/answers/{record['questions'][0]['id']}",
            json={
                "answer_text": text,
            },
        )
        assert response.status_code == 200
        assert client.post(f"{path}/submit").json()["pending"]
        scored = client.post(f"{path}/grade")
        assert scored.status_code == 200
        document = scored.json()
        assert document["earned_marks"] == "1.00" and not document["pending"]
        point = document["questions"][0]["feedback"]["essay"]["points"][0]
        assert point["evidence"] in text
        assert client.post(f"{path}/grade").json() == document
    finally:
        del app.dependency_overrides[grading_service]


@pytest.mark.integration
def test_rewrite_uses_saved_rubric_and_does_not_change_exam_marks(
    exam_context, postgres_engine, monkeypatch,
) -> None:
    client, papers, _ = exam_context
    calls = []

    class FakeLLM:
        def request(self, system, prompt, schema, *, max_output):
            assert "වැසි ජලය" in prompt
            calls.append(prompt)
            return schema.model_validate({
                "points": [{"position": 1, "met": True, "evidence": "වැසි ජලය"}],
            })

    monkeypatch.setitem(app.dependency_overrides, grading_service, lambda: EssayGrader(FakeLLM()))
    record = client.post("/sessions", json={
        "paper_id": papers["essay"], "mode": "essay", "question_count": 1,
    }).json()
    question_id = record["questions"][0]["id"]
    path = f"/sessions/{record['id']}"
    recovery = f"{path}/recovery/{question_id}"
    assert client.put(f"{path}/answers/{question_id}", json={"answer_text": "ජලය ඇත."}).is_success
    assert client.get(recovery).status_code == 404
    assert client.post(f"{path}/submit").is_success
    assert client.get(recovery).status_code == 404
    original = client.post(f"{path}/grade").json()
    assert original["earned_marks"] == "0.00"
    assert client.get(recovery).json()["rewrite"] is None
    with Session(postgres_engine) as db, db.begin():
        point = db.scalar(select(RubricPoint).where(RubricPoint.question_id == question_id))
        point.text = "Changed after the original grade"
    change = {"answer": "වැසි ජලය රැස් කළ හැකිය.", "model": "local"}
    response = client.post(recovery, json=change)
    assert response.is_success, response.text
    saved = response.json()
    assert saved["original"]["answer"] == "ජලය ඇත."
    assert saved["rewrite"]["feedback"]["awarded"] == "1.00"
    assert client.get(recovery).json() == saved
    assert client.post(recovery, json=change).json() == saved
    assert len(calls) == 2
    assert client.get(f"{path}/result").json() == original
    assert client.post(recovery, json={"answer": "  "}).status_code == 422
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(id=999))
    assert client.get(recovery).status_code == 404
    assert client.post(recovery, json=change).status_code == 404


@pytest.mark.integration
def test_verified_model_set_to_result(exam_context, postgres_engine):
    from app.models import TextbookChunk
    from app.services.model_mcqs import Batch, Draft, Request, Verified, generate

    client, _, _ = exam_context
    with Session(postgres_engine) as db, db.begin():
        subject = db.scalar(select(Subject.id).where(Subject.slug == "science"))
        doc = Document(subject_id=subject, type="textbook", path="grade-ten",
                       status="extracted", sha256="d"*64)
        db.add(doc)
        db.flush()
        chunk = TextbookChunk(document_id=doc.id, book="Grade 10 Science", chapter="Water",
                              section="Storage", pdf_page=2, position=1, language="en",
                              source_sha256=doc.sha256, text="Water is stored in tanks. "*5)
        db.add(chunk)
        db.flush()
        chunk_id = chunk.id
    entries=client.get(f"/exam/chapters?subject_id={subject}").json()
    assert entries[0]["grade"]==10 and entries[0]["id"]==chunk_id

    class Fake:
        def request(self, system, text, schema, **kwargs):
            if schema==Batch:
                return Batch(items=[Draft(passage=chunk_id, stem="Where is water stored?",
                    options=["Tanks","Paper","Wire","Cloth"], answer=1,
                    quote="Water is stored in tanks.", explanation="Tanks hold water.",
                    difficulty="easy")])
            return Verified(accepted_indices=[0])

    ready=generate(postgres_engine,Request(subject_id=subject,chapter_id=chunk_id,
        count=5,difficulty="mixed",model="gemini-3.5-flash-lite"),Fake())
    assert len(ready.ids)==1
    exam=client.post("/sessions",json={"mode":"mcq","source":"mixed","subject_id":subject,
                                        "generated_ids":ready.ids}).json()
    assert len(exam["questions"][0]["options"])==4
    assert "explanation" not in exam["questions"][0]
    row=client.post(f"/sessions/{exam['id']}/submit").json()["questions"][0]
    assert row["accepted"]==[1] and row["reference"]["pdf_page"]==2
    assert row["explanation"]=="Tanks hold water."
