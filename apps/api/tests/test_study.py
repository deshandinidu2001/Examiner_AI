import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.grading.review import (
    ReviewMatch,
    ScanContext,
    TopicMatch,
    locate_answer,
    locate_mcq_topic,
    scanned_context,
)
from app.guardrails.policy import ClaimCheck, Rewrite, ScopeCheck, SearchTranslation, StudyPolicy
from app.ingest.topics import chapter_slug
from app.llm.gemini import GeminiSettings
from app.main import app
from app.models import Document, Subject, TextbookChunk, Topic, User
from app.retrieval.rerank import BgeReranker
from app.retrieval.search import HybridRetriever, Passage, fuse, word_query
from app.routers.study import study_service
from app.schemas.study import AskRequest
from app.services.auth import consume_usage
from app.services.study import StudyService
from evals.smoke import FakeLLM, run_smoke

SOURCE = Passage(
    3, 2, "Practice text", "Water", "Rain", 7, "5", "ශ්‍රී ලංකාවේ වැසි ජලය එකතු කළ හැකිය.", 0.9
)


class SourceRetriever:
    def __init__(self, source: Passage) -> None:
        self.source = source

    def search(self, question: str, subject: str | None = None) -> list[Passage]:
        assert subject == "science"
        return [self.source]


@pytest.mark.parametrize("model", ["local", "gemini-3.8-flash"])
def test_stream_emits_verified_citations_and_nfc_deltas(
    model: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected = []

    def fake_gemini(model_name):
        selected.append(model_name)
        return FakeLLM()

    monkeypatch.setattr("app.routers.study.enabled", lambda: False)
    monkeypatch.setattr(
        "app.routers.study.GeminiSettings",
        lambda: GeminiSettings(gemini_api_key="offline-fixture"),
    )
    monkeypatch.setattr("app.routers.study.gemini_gateway", fake_gemini)
    app.dependency_overrides[study_service] = lambda: StudyService(
        SourceRetriever(SOURCE), FakeLLM()
    )
    app.dependency_overrides[consume_usage] = lambda: User(id=1)
    try:
        with TestClient(app) as client:
            response = client.post(
                "/ask",
                json={
                    "question": "වැසි ජලය එකතු කරන්නේ කෙසේ ද?",
                    "subject": "science",
                    "model": model,
                },
            )
            assert "text/event-stream" in response.headers["content-type"]
            assert response.status_code == 200
            assert "event: citations" in response.text and '"pdf_page": 7' in response.text
            assert "event: delta" in response.text and '"language": "si"' in response.text
            assert '"refused": false' in response.text
            assert selected == ([] if model == "local" else [model])
    finally:
        del app.dependency_overrides[study_service]
        del app.dependency_overrides[consume_usage]


def test_weak_retrieval_and_an_unverifiable_quote_trigger_refusal() -> None:
    weak = Passage(3, 2, "Practice text", None, None, 7, None, SOURCE.text, 0.1)

    class FakeFabrication:
        def request(self, system, text, schema, *, max_output):
            return schema.model_validate(
                {
                    "answer": "Fabricated content.",
                    "evidence": [{"chunk_id": 3, "quote": "This was invented."}],
                }
            )

    request = AskRequest(question="Where is this claim supported?", subject="science")
    assert StudyService(SourceRetriever(weak), FakeFabrication()).answer(request).refused
    assert StudyService(SourceRetriever(SOURCE), FakeFabrication()).answer(request).refused


def test_answer_review_only_links_a_verified_quote() -> None:
    class ReviewModel:
        def request(self, system, text, schema, *, max_output):
            assert schema is ReviewMatch
            return schema(evidence={"chunk_id": 3, "quote": self.quote})

    model = ReviewModel()
    model.quote = SOURCE.text
    service = StudyService(SourceRetriever(SOURCE), model)
    result = locate_answer(service, "science", "වැසි ජලය?", ["එකතු කළ හැකිය"])
    assert result and result.pdf_page == 7 and result.quote == SOURCE.text
    model.quote = "A made-up quotation."
    assert locate_answer(service, "science", "වැසි ජලය?", ["එකතු කළ හැකිය"]) is None


def test_mcq_review_returns_chapter_and_section_for_a_verified_topic() -> None:
    class Model:
        def request(self, system, text, schema, *, max_output):
            assert schema is TopicMatch
            return schema(
                topic="වැසි ජලය", match="answer",
                evidence={"chunk_id": 3, "quote": self.quote},
            )

    model = Model()
    model.quote = SOURCE.text
    service = StudyService(SourceRetriever(SOURCE), model)
    result = locate_mcq_topic(service, "science", "වැසි ජලය?", [], "si")
    assert result and result.topic == "වැසි ජලය" and result.match == "topic"
    assert (result.chapter, result.section, result.pdf_page) == ("Water", "Rain", 7)
    model.quote = "The cited phrase is invented."
    assert locate_mcq_topic(service, "science", "වැසි ජලය?", [], "si") is None


def test_scan_context_uses_one_checked_page_and_rejects_the_wrong_number(tmp_path: Path) -> None:
    class Model:
        number = 6

        def request(self, system, text, schema, *, max_output, jpeg):
            assert schema is ScanContext
            assert jpeg.startswith(b"\xff\xd8")
            return schema(question_number=self.number, text="Original question wording.")

    file = tmp_path / "original.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "6. Original question wording.")
        pdf.save(file)
    checksum = sha256(file.read_bytes()).hexdigest()
    model = Model()
    assert scanned_context(model, file, checksum, 1, 6, [2]) == "Original question wording."
    assert scanned_context(model, file, "0" * 64, 1, 6, [2]) == ""
    assert scanned_context(model, file, checksum, 2, 6, [2]) == ""
    model.number = 7
    assert scanned_context(model, file, checksum, 1, 6, [2]) == ""


def test_english_retry_uses_sinhala_and_keeps_subject_and_topic() -> None:
    en = "How can we collect rainwater?"
    si = "වැසි ජලය එකතු කරන්නේ කෙසේද?"
    queries = []

    class Search:
        def search(self, question, subject, topic_id):
            assert (subject, topic_id) == ("science", 8)
            queries.append(question)
            return [SOURCE] if question == si else []

    class Model(FakeLLM):
        def request(self, system, text, schema, *, max_output):
            if schema is ScopeCheck:
                return schema(allowed=True)
            if schema is SearchTranslation:
                return schema(translation=si)
            if schema is ClaimCheck:
                assert en in text
                return schema(grounded=True)
            return super().request(system, text, schema, max_output=max_output)

    model = Model()
    service = StudyService(Search(), model, policy=StudyPolicy(model), translate_english=True)
    answer = service.answer(AskRequest(question=en, subject="science", topic_id=8, language="en"))
    assert queries == [en, si]
    assert answer.language == "en" and answer.citations[0].pdf_page == SOURCE.pdf_page


@pytest.mark.parametrize(("question", "normalized", "preference", "expected_language"), [
    ("wesi jalaya ekathu karanne kohomada?", "වැසි ජලය එකතු කරන්නේ කෙසේද?", None, "si"),
    ("වැසි ජලය එකතු කරන්නේ kohomada?", "වැසි ජලය එකතු කරන්නේ කෙසේද?", None, "si"),
    ("wesi jalaya kiyanne mokakda?", "වැසි ජලය යනු කුමක්ද?", "en", "en"),
    ("What is rainwater?", None, None, "en"),
])
def test_study_search_normalizes_singlish_and_keeps_verified_sources(
    question, normalized, preference, expected_language,
) -> None:
    query = normalized or question

    class Search:
        def search(self, text, subject, topic_id):
            assert (text, subject, topic_id) == (query, "science", 8)
            return [SOURCE]

    class Model(FakeLLM):
        def request(self, system, text, schema, *, max_output):
            if schema is ScopeCheck:
                return schema(allowed=True, sinhala_question=normalized)
            if schema is Rewrite:
                assert query in text
                return schema(question=query)
            if schema is ClaimCheck:
                assert query in text
                return schema(grounded=True)
            assert f"Answer in {'Sinhala' if expected_language == 'si' else 'English'}." in system
            return super().request(system, text, schema, max_output=max_output)

    model = Model()
    result = StudyService(Search(), model, policy=StudyPolicy(model)).answer(
        AskRequest(question=question, subject="science", topic_id=8, language=preference),
        {"summary": "වැසි ජලය ගැන කලින් කතා කළා."},
    )
    assert result.language == expected_language and not result.refused
    assert result.citations[0].quote == SOURCE.text


@pytest.mark.parametrize("question", ["gamika mnd karanne", "gamikage karayabaraya mokkada"])
def test_singlish_paraphrases_find_the_same_verified_textbook_page(question: str) -> None:
    brief = "ගමිකයා කරන්නේ කුමක්ද?"
    canonical = "ගමිකයාගේ කාර්යභාරය කුමක්ද?"
    normalized = brief if question == "gamika mnd karanne" else canonical
    source = Passage(
        4, 2, "Synthetic history text", None, None, 43, "33",
        "ගමිකයා ගමේ පොදු කටයුතු සංවිධානය කළේය.", 0.9,
    )
    weak = Passage(5, 2, source.book, None, None, 42, "32", "ගමක ගෙවල් තිබිණි.", 0.5)
    queries = []

    class Search:
        def search(self, query, subject, topic_id):
            assert (subject, topic_id) == ("history", 8)
            queries.append(query)
            return [source] if query == canonical else [weak]

    class Model(FakeLLM):
        def request(self, system, text, schema, *, max_output):
            if schema is ScopeCheck:
                return schema(allowed=True, sinhala_question=normalized)
            if schema is Rewrite:
                assert brief in text
                return schema(question=canonical)
            if schema is ClaimCheck:
                return schema(grounded=source.text in text)
            return super().request(system, text, schema, max_output=max_output)

    model = Model()
    answer = StudyService(Search(), model, policy=StudyPolicy(model)).answer(
        AskRequest(question=question, subject="history", topic_id=8),
    )
    assert queries == ([brief, canonical] if normalized == brief else [canonical])
    assert answer.language == "si" and not answer.refused
    assert answer.citations[0].pdf_page == 43
    assert answer.citations[0].printed_page == "33"


def test_rrf_promotes_documents_seen_by_both_retrievers() -> None:
    second = Passage(5, 2, "Practice text", None, None, 8, None, "An original fact.")
    assert [item.id for item in fuse([SOURCE, second], [second])] == [5, 3]
    assert word_query("සූර්ය බලය (OR #3)") == '"සූර්ය" OR "බලය" OR "or"'
    assert run_smoke() == {"en": 5, "si": 5}


def test_auto_reranker_retries_on_cpu_after_cuda_memory_error(monkeypatch, tmp_path) -> None:
    class OutOfMemoryError(RuntimeError):
        pass

    devices = []
    cleared = []
    cuda = SimpleNamespace(is_available=lambda: True, empty_cache=lambda: cleared.append(True))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        cuda=cuda, OutOfMemoryError=OutOfMemoryError,
    ))
    reranker = BgeReranker(tmp_path, "auto")

    def score(question, passages):
        devices.append(reranker.device)
        if reranker.device == "cuda":
            raise OutOfMemoryError()
        return [0.9]

    monkeypatch.setattr(reranker, "_score", score)
    assert reranker.score("වැසි ජලය?", [SOURCE.text]) == [0.9]
    assert reranker.score("වැසි ජලය?", [SOURCE.text]) == [0.9]
    assert devices == ["cuda", "cpu", "cpu"] and cleared == [True]


@pytest.mark.integration
def test_postgres_hybrid_search_filters_subject_and_keeps_page_reference(
    postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    row = np.zeros(1024, dtype=np.float32)
    row[0] = 1

    class FakeEmbedding:
        profile = "synthetic"

        def offsets(self, text):
            return [(0, len(text))]

        def embed(self, texts):
            return np.array([row for _ in texts])

    class FakeReranker:
        def score(self, question, passages):
            return [0.9 for _ in passages]

    with Session(postgres_engine) as session, session.begin():
        for subject in session.scalars(select(Subject)):
            doc = Document(
                subject_id=subject.id,
                path=f"{subject.slug}-synthetic",
                type="textbook",
                sha256="a" * 64,
                status="extracted",
            )
            session.add(doc)
            session.flush()
            if subject.slug == "science":
                topic = Topic(
                    subject_id=subject.id,
                    slug=chapter_slug(doc.id, "1"),
                    name="Solar energy",
                    language="en",
                )
                session.add(topic)
                session.flush()
                topic_id = topic.id
            session.add(
                TextbookChunk(
                    document_id=doc.id,
                    book=subject.slug,
                    chapter="1",
                    pdf_page=9,
                    printed_page="7",
                    position=1,
                    language="en",
                    text="A solar battery stores electrical energy.",
                    embedding=row,
                    source_sha256=doc.sha256,
                    embedding_profile="synthetic",
                )
            )
    retrieval = HybridRetriever(postgres_engine, FakeEmbedding(), FakeReranker())
    query = "What does a solar battery store?"
    found = retrieval.search(query, "science")
    assert [(item.book, item.pdf_page, item.printed_page) for item in found] == [
        ("science", 9, "7")
    ]
    assert retrieval.search(query, topic_id=topic_id) == found
    assert retrieval.search(query, "history", topic_id) == []
