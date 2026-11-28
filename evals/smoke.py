import json
from collections import Counter
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from app.retrieval.search import WORD, Passage
from app.schemas.study import AskRequest, GroundedAnswer
from app.services.study import StudyService

Response = TypeVar("Response", bound=BaseModel)
DATASET = Path(__file__).parent / "datasets/smoke.jsonl"
COMMON_WORDS = {
    "are",
    "does",
    "how",
    "is",
    "the",
    "of",
    "to",
    "what",
    "which",
    "why",
    "කුමක්",
    "කෙසේ",
    "යනු",
    "කරන්නේ",
    "වන්නේ",
    "ඇයි",
}


class FakeLLM:
    def request(
        self, system: str, text: str, schema: type[Response], *, max_output: int
    ) -> Response | None:
        if schema is not GroundedAnswer:
            return None
        passages = json.loads(text)["passages"]
        if not passages:
            return None
        first = passages[0]
        return schema.model_validate(
            {
                "answer": first["text"],
                "evidence": [{"chunk_id": first["chunk_id"], "quote": first["text"]}],
            }
        )


class SyntheticSearch:
    def __init__(self, fixture: list[dict[str, int | str]]) -> None:
        self.entries = [(row, set(WORD.findall(str(row["passage"]).casefold()))) for row in fixture]
        self.frequencies = Counter(word for _, words in self.entries for word in words)

    def search(self, question: str, subject: str | None = None) -> list[Passage]:
        terms = set(WORD.findall(question.casefold())) - COMMON_WORDS
        hits = []
        for row, words in self.entries:
            score = sum(1 / self.frequencies[word] for word in sorted(terms & words))
            if score:
                hits.append((score, row))
        hits.sort(key=lambda item: (-item[0], int(item[1]["id"])))
        return [
            Passage(
                int(row["id"]),
                1,
                "Synthetic study passages",
                None,
                None,
                int(row["id"]),
                str(row["id"]),
                str(row["passage"]),
                0.9,
            )
            for _, row in hits[:5]
        ]


def run_smoke() -> dict[str, int]:
    fixture = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    service = StudyService(SyntheticSearch(fixture), FakeLLM())
    counts: Counter[str] = Counter()
    for row in fixture:
        answer = service.answer(AskRequest(question=row["question"], language=row["language"]))
        assert not answer.refused, f"Synthetic case {row['id']} has no citation."
        assert answer.citations[0].chunk_id == row["id"], f"Wrong source for {row['id']}."
        assert answer.language == row["language"]
        counts[answer.language] += 1
    return dict(counts)


if __name__ == "__main__":
    print(json.dumps(run_smoke(), ensure_ascii=False))
