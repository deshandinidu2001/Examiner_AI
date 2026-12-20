"""Original study guides keyed to the exact textbook edition and PDF pagination."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from unicodedata import normalize

from app.schemas.learning import LessonContent

EDITIONS = {
    "0020b97fe986543dbec3528ee6ec308d032f1c4d1d8fc7d704de7d309c122c7d": ("science10", 424),
    "e331559a8bbe1f5e041faaf306515a5674763bebb551cc7ec7197eb5fb79b698": ("science11", 451),
    "81c7d75c7eb682a76b196afcaad67dca73becb839079d524f0428c29384892c6": ("history10", 148),
    "9fc81edf312826896dfab3442ee6a948288ad7a080e0348b9f6bd57cf852eb2d": ("history11", 168),
    "da2dfb1eac70bfed8668a7523956bbcb07ccd60effa316c3368310c085f72d21": ("buddhism10", 144),
    "91645a62654e4322fc523f0911cee9f840d55c1fc6423851d2f73329ebc5999b": ("buddhism11", 190),
}


@dataclass(frozen=True)
class Guide:
    start: int
    title: str
    focus: str
    prompt: str
    example: str
    caution: str

    @property
    def choices(self) -> list[str]:
        return self.prompt.split("[")[1].split("]")[0].split("/")

    def sentence(self, word: str) -> str:
        return self.prompt.split("[")[0] + word + self.prompt.split("]")[1]

    @property
    def concept(self) -> str:
        return self.sentence(self.choices[0])

    def content(self, stop: int) -> LessonContent:
        return LessonContent.model_validate(
            {
                "sections": [{"title": self.focus, "paragraphs": [self.concept]}],
                "examples": [{"title": "Apply the idea", "paragraphs": [self.example]}],
                "key_theory": [self.concept, "Exam tip — " + self.caution],
                "notes": {
                    "short": [self.concept],
                    "medium": [self.concept, self.caution],
                    "detailed": [self.concept, self.example, self.caution],
                },
                "reading_pages": list(range(self.start, stop)),
                "references": [{"pdf_page": self.start, "label": self.title}],
            }
        )


@lru_cache(maxsize=6)
def guides(digest: str) -> tuple[Guide, ...]:
    name, _ = EDITIONS[digest]
    path = Path(__file__).with_name("guides") / (name + ".txt")
    result = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        start, *fields = normalize("NFC", line).split("|")
        result.append(Guide(int(start), *fields))
    return tuple(result)


@lru_cache(maxsize=6)
def chapter_map(digest: str) -> dict[int, str | None]:
    rows = guides(digest)
    mapping = dict.fromkeys(range(1, EDITIONS[digest][1] + 1), None)
    for n, guide in enumerate(rows, 1):
        stop = rows[n].start if n < len(rows) else len(mapping) + 1
        for page in range(guide.start, stop):
            mapping[page] = str(n)
    return mapping
