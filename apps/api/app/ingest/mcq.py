import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

OPTION_ORDERS = ("12345", "ABCDE", "අආඉඊඋ")
OPTION_LABELS = "1-5A-Eඅආඉඊඋ"
QUESTION_START = re.compile(
    r"(?m)^[ \t]*[|•]*[ \t]*(?:Question[ \t]+)?"
    r"(?P<number>\d{1,2})(?:[ \t]*[.),:](?:[ \t]+|(?!\d))|[ \t]+(?=[^\d\n]))",
    re.IGNORECASE,
)
WRAPPED_OPTION = re.compile(
    rf"(?<!\w)\(\s*([{OPTION_LABELS}])\s*[)\]]|(?<![\w(])([{OPTION_LABELS}])\s*\)",
    re.IGNORECASE,
)
LINE_OPTION = re.compile(rf"(?m)^[ \t]*([{OPTION_LABELS}])[.)][ \t]+", re.IGNORECASE)
KEY_HEADING = re.compile(
    r"\b(?:answer key|correct answers|correct options)\b|පිළිතුරෙහි\s+අංකය|පිළිතුරු\s+යතුර",
    re.IGNORECASE,
)
KEY_ENTRY = re.compile(
    rf"(?i)^\s*(\d{{1,2}})\s*(?:[).:\-–=|]\s*|\s+)"
    rf"\(?\s*([{OPTION_LABELS}])\s*\)?\s*\.?\s*$"
)
KEY_COLUMN = re.compile(
    rf"(?i)(\d{{1,2}})[ \t]*[).:\-–=][ \t]*\(?([{OPTION_LABELS}])\)?(?=\s|\||$)"
)
MULTIPLE_ANSWERS = re.compile(
    rf"(?i)^\s*(\d{{1,2}})\s*(?:[).:\-–=|]\s*|\s+)"
    rf"(?:\(?[{OPTION_LABELS}]\)?\s*[/,]\s*\(?[{OPTION_LABELS}]\)?"
    r"|ALL(?:\s+(?:OPTIONS|ANSWERS))?)\s*$"
)
FOOTER = re.compile(r"(?im)^\s*[\[(]?(?:see|turn over|continued on|හතරවන|පස්වන|දෙවන|තුන්වන).*$")


def clean(value: str) -> str:
    return " ".join(normalize("NFC", value).split())


def answer_position(label: str) -> int | None:
    label = label.strip().upper()
    if len(label) != 1:
        return None
    return next((order.index(label) + 1 for order in OPTION_ORDERS if label in order), None)


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=1)
    text: str = Field(min_length=1)


class ParsedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stem: str = Field(min_length=1)
    options: list[Choice] = Field(min_length=4, max_length=5)

    @model_validator(mode="after")
    def validate_option_order(self) -> "ParsedQuestion":
        self.stem = clean(self.stem)
        if not any(char.isalpha() for char in self.stem):
            raise ValueError("A question stem must contain text.")
        for option in self.options:
            option.text = clean(option.text)
            option.label = option.label.upper()
        labels = "".join(option.label for option in self.options)
        if not any(order.startswith(labels) for order in OPTION_ORDERS):
            raise ValueError("Options must use one complete label sequence.")
        texts = {option.text.casefold() for option in self.options}
        if "" in texts or len(texts) != len(self.options):
            raise ValueError("Options must have distinct, non-empty text.")
        return self


@dataclass(frozen=True, slots=True)
class QuestionBlock:
    number: int
    page: int
    raw_text: str
    body: str


def question_blocks(
    pages: Mapping[int, str], expected: int, option_count: int
) -> dict[int, list[QuestionBlock]]:
    blocks: dict[int, list[QuestionBlock]] = defaultdict(list)
    for page, value in sorted(pages.items()):
        value = normalize("NFC", value)
        anchors = [
            marker
            for marker in QUESTION_START.finditer(value)
            if 1 <= int(marker["number"]) <= max(expected, option_count)
        ]
        option_anchors = set()
        for index in range(1, len(anchors) - option_count + 1):
            run = anchors[index : index + option_count]
            if all(
                int(marker["number"]) == position and LINE_OPTION.match(value, marker.start())
                for position, marker in enumerate(run, 1)
            ):
                option_anchors.update(marker.start() for marker in run)
        anchors = [
            marker
            for marker in anchors
            if marker.start() not in option_anchors and int(marker["number"]) <= expected
        ]
        for index, marker in enumerate(anchors):
            number = int(marker["number"])
            following = next(
                (item for item in anchors[index + 1 :] if int(item["number"]) > number),
                None,
            )
            end = following.start() if following else len(value)
            body = FOOTER.sub("", value[marker.end() : end]).strip()
            if body:
                blocks[number].append(
                    QuestionBlock(number, page, value[marker.start() : end].strip(), body)
                )
    return dict(blocks)


def parse_question(body: str, expected_options: int) -> ParsedQuestion | None:
    for pattern in (WRAPPED_OPTION, LINE_OPTION):
        markers = list(pattern.finditer(body))
        labels = [next(group.upper() for group in marker.groups() if group) for marker in markers]
        # More than one option run often means OCR missed the next question number.
        if len(markers) != expected_options:
            continue
        try:
            return ParsedQuestion(
                stem=body[: markers[0].start()],
                options=[
                    Choice(
                        label=label,
                        text=body[marker.end() : markers[index + 1].start()]
                        if index + 1 < len(markers)
                        else body[marker.end() :],
                    )
                    for index, (marker, label) in enumerate(zip(markers, labels, strict=True))
                ],
            )
        except ValidationError:
            continue
    return None


def read_answer_key(pages: Sequence[str], expected: int) -> dict[int, int]:
    candidates: dict[int, set[int]] = defaultdict(set)
    withheld: set[int] = set()
    for page in pages:
        heading = KEY_HEADING.search(page)
        if heading is None:
            continue
        found = []
        for line in page[heading.end() :].splitlines():
            multiple = MULTIPLE_ANSWERS.fullmatch(line)
            if multiple:
                withheld.add(int(multiple[1]))
                continue
            entry = KEY_ENTRY.fullmatch(line)
            entries = [entry] if entry else list(KEY_COLUMN.finditer(line))
            if not entry and KEY_COLUMN.sub("", line).strip(" \t|"):
                continue
            found.extend(
                (int(item[1]), answer_position(item[2]))
                for item in entries
                if 1 <= int(item[1]) <= expected
            )
        if len({number for number, _ in found}) >= min(3, expected):
            for number, position in found:
                if position is not None:
                    candidates[number].add(position)
    return {
        number: values.pop()
        for number, values in candidates.items()
        if len(values) == 1 and number not in withheld
    }


def grounded_question(question: ParsedQuestion, body: str, expected_options: int) -> bool:
    if len(question.options) != expected_options:
        return False
    # Validate the whole response against the source, including visible option labels.
    pattern = re.escape(question.stem)
    for option in question.options:
        label = re.escape(option.label)
        pattern += rf"\s*[\[({{]?\s*{label}\s*[\])}}.:=–-]\s*{re.escape(option.text)}"
    return re.fullmatch(pattern, clean(body), flags=re.IGNORECASE) is not None
