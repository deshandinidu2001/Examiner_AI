import json
import os
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy import Engine, select

from app.models import Document, TextbookChunk, Topic
from app.retrieval.search import WORD, Passage

SLUG = "demo-water"
DEMO_PDF = Path("output/demo/demo-water/textbook.pdf")
TERMS = {"water", "rainwater", "garden", "barrel", "ජලය", "වැසි", "ජල", "බැරලයක", "වත්තේ"}
Response = TypeVar("Response", bound=BaseModel)


def enabled() -> bool:
    return os.environ.get("EXAMINER_DEMO_MODE", "").lower() == "true"


def relevant(text: str) -> bool:
    return bool(TERMS.intersection(WORD.findall(text.casefold())))


class DemoSearch:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def search(
        self, question: str, subject: str | None = None, topic_id: int | None = None,
    ) -> list[Passage]:
        if (subject and subject != SLUG) or not relevant(question):
            return []
        query = (
            select(
                TextbookChunk.id, TextbookChunk.document_id, TextbookChunk.book,
                TextbookChunk.chapter, TextbookChunk.section, TextbookChunk.pdf_page,
                TextbookChunk.printed_page, TextbookChunk.text,
            )
            .join_from(TextbookChunk, Document)
            .where(
                Document.path == DEMO_PDF.as_posix(), Document.status == "extracted",
                Document.sha256 == TextbookChunk.source_sha256,
            )
        )
        if topic_id:
            query = query.join(Topic, Document.subject_id == Topic.subject_id).where(
                Topic.id == topic_id
            )
        with self.engine.connect() as db:
            passages = [Passage(*row, score=0.9) for row in db.execute(query)]
        return sorted(passages, key=lambda item: item.pdf_page)


class DemoModel:
    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int,
    ) -> Response | None:
        name = schema.__name__
        if name == "Judgment":
            lines = text.splitlines()
            rubric = json.loads(lines[0])["rubric"]
            answer = json.loads(lines[-2])
            return schema.model_validate({"points": [
                {
                    "position": point["position"], "met": point["criterion"] in answer,
                    "evidence": point["criterion"] if point["criterion"] in answer else None,
                }
                for point in rubric
            ]})
        payload = json.loads(text)
        if name == "ScopeCheck":
            return schema.model_validate({"allowed": relevant(payload)})
        if name == "ClaimCheck":
            return schema.model_validate({"grounded": payload["answer"] in payload["passages"]})
        if name == "GroundedAnswer":
            index = 1 if "Answer in Sinhala." in system else 0
            entries = payload["passages"]
            if len(entries) < 2:
                index = 0
            item = entries[index]
            return schema.model_validate({
                "answer": item["text"],
                "evidence": [{"chunk_id": item["chunk_id"], "quote": item["text"]}],
            })
        if name in {"ReviewMatch", "TopicMatch"}:
            match = {"topic": "වැසි ජලය" if payload.get("language") == "si" else "Rainwater",
                     "match": "answer"} if name == "TopicMatch" else {}
            for item in payload["passages"]:
                for expected in payload["expected_answers"]:
                    if len(expected) >= 8 and expected in item["text"]:
                        return schema.model_validate({
                            **match,
                            "evidence": {"chunk_id": item["chunk_id"], "quote": expected},
                        })
            return schema.model_validate({**match, "evidence": None})
        if name == "QuestionCheck":
            return schema.model_validate({"valid": True})
        if name == "QuestionDraft":
            passage = payload["passage"]
            stem = (
                "පාසල් වත්තේ වැසි ජලය රැස් කිරීම විස්තර කරන්න."
                if payload["language"] == "si" else "Describe rainwater collection in the garden."
            )
            return schema.model_validate({
                "stem": stem, "model_answer": passage,
                "rubric": [{"criterion": passage, "evidence": passage, "marks": 2}],
            })
        return None
