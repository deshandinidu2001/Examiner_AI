from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import isfinite
from threading import Lock
from time import perf_counter
from typing import Protocol

import regex
from sqlalchemy import Engine, and_, func, or_, select

from app.core.telemetry import completed
from app.ingest.bge_m3 import TextEmbedder
from app.ingest.textbook_chunks import grapheme_boundaries, grapheme_floor
from app.models import Document, Subject, TextbookChunk
from app.retrieval.topics import topic_chapters

WORD = regex.compile(r"[\p{L}\p{M}\p{N}\u200D]{2,}")


@dataclass(frozen=True, slots=True)
class Passage:
    id: int
    document_id: int
    book: str
    chapter: str | None
    section: str | None
    pdf_page: int
    printed_page: str | None
    text: str
    score: float = 0


class Search(Protocol):
    def search(
        self, question: str, subject: str | None = None, topic_id: int | None = None,
        *, lesson_scope: tuple[int, str, str] | None = None,
    ) -> list[Passage]: ...


class Reranker(Protocol):
    def score(self, question: str, passages: Sequence[str]) -> list[float]: ...


def stage(name: str, started: float) -> None:
    completed(f"study.{name}", started)


def word_query(question: str) -> str:
    terms = list(dict.fromkeys(WORD.findall(question.casefold())))[:24]
    return " OR ".join(f'"{word}"' for word in terms)


def fuse(*ranked: Sequence[Passage], limit: int = 30) -> list[Passage]:
    candidates = {}
    scores: Counter[int] = Counter()
    for mode in ranked:
        seen = set()
        for position, passage in enumerate(mode, 1):
            if passage.id in seen:
                continue
            seen.add(passage.id)
            candidates[passage.id] = passage
            scores[passage.id] += 1 / (60 + position)
    ids = sorted(scores, key=lambda key: (-scores[key], key))
    return [candidates[key] for key in ids[:limit]]


class HybridRetriever:
    def __init__(self, engine: Engine, embedder: TextEmbedder, reranker: Reranker) -> None:
        self.engine = engine
        self.embedder = embedder
        self.reranker = reranker
        self.embedding_lock = Lock()

    def search(
        self, question: str, subject: str | None = None, topic_id: int | None = None,
        *, lesson_scope: tuple[int, str, str] | None = None,
    ) -> list[Passage]:
        started = perf_counter()
        offsets = self.embedder.offsets(question)
        boundaries = grapheme_boundaries(question)
        embedded_query = (
            question[: grapheme_floor(boundaries, offsets[400][0])]
            if len(offsets) > 400
            else question
        )
        with self.embedding_lock:
            vector = self.embedder.embed([embedded_query])[0].tolist()
        stage("embed", started)

        started = perf_counter()
        base = (
            select(
                TextbookChunk.id,
                TextbookChunk.document_id,
                TextbookChunk.book,
                TextbookChunk.chapter,
                TextbookChunk.section,
                TextbookChunk.pdf_page,
                TextbookChunk.printed_page,
                TextbookChunk.text,
            )
            .join_from(TextbookChunk, Document)
            .join(Subject, Subject.id == Document.subject_id)
            .where(
                Document.type == "textbook",
                Document.status == "extracted",
                TextbookChunk.source_sha256 == Document.sha256,
            )
        )
        if subject:
            base = base.where(Subject.slug == subject)
        if lesson_scope:
            document, chapter, checksum = lesson_scope
            base = base.where(
                TextbookChunk.document_id == document,
                TextbookChunk.chapter == chapter,
                TextbookChunk.source_sha256 == checksum,
            )
        with self.engine.connect() as connection:
            if topic_id:
                chapters = topic_chapters(connection, topic_id)
                if not chapters:
                    return []
                base = base.where(
                    or_(
                        *(
                            and_(
                                TextbookChunk.document_id == document,
                                TextbookChunk.chapter == chapter,
                            )
                            for document, chapter in chapters
                        )
                    )
                )
            distance = TextbookChunk.embedding.cosine_distance(vector)
            dense_query = (
                base.where(
                    TextbookChunk.embedding.is_not(None),
                    TextbookChunk.embedding_profile == self.embedder.profile,
                )
                .order_by(distance)
                .limit(30)
            )
            dense = [Passage(*row) for row in connection.execute(dense_query)]
            keywords = []
            if query := word_query(question):
                tsquery = func.websearch_to_tsquery("simple", query)
                rank = func.ts_rank_cd(TextbookChunk.tsv, tsquery)
                keyword_query = (
                    base.where(TextbookChunk.tsv.op("@@")(tsquery))
                    .order_by(rank.desc(), TextbookChunk.id)
                    .limit(30)
                )
                keywords = [Passage(*row) for row in connection.execute(keyword_query)]
        candidates = fuse(dense, keywords)
        stage("retrieve", started)
        if not candidates:
            return []
        started = perf_counter()
        scores = self.reranker.score(question, [passage.text for passage in candidates])
        if len(scores) != len(candidates) or any(
            not isfinite(score) or not 0 <= score <= 1 for score in scores
        ):
            raise ValueError("The reranker returned invalid relevance scores.")
        ranked = [
            replace(passage, score=score) for passage, score in zip(candidates, scores, strict=True)
        ]
        ranked.sort(key=lambda item: -item.score)
        stage("rerank", started)
        return ranked[:5]
