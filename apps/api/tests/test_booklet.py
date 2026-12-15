from base64 import b64encode
from io import BytesIO

import pytest
from PIL import Image
from pydantic import ValidationError

from app.grading.booklet import valid_review
from app.schemas.booklet import JPEG_PREFIX, ReviewPoint, Script, ScriptReview
from app.schemas.exam import Setup


def test_only_attempted_questions_and_supplied_scheme_pages_are_accepted() -> None:
    point = ReviewPoint(number=2, scheme_page=8, awarded=1, possible=2, feedback="ජලය")
    report = ScriptReview(questions=[point], note="")
    assert valid_review(report, [8, 9], [2], 9)
    assert not valid_review(report, [8, 9], [1], 9)
    assert not valid_review(report, [12, 13], [2], 9)
    report.questions.append(point)
    assert not valid_review(report, [8, 9], [2], 9)


def test_booklet_normalizes_text_and_preserves_the_order_of_images() -> None:
    data = BytesIO()
    Image.new("RGB", (30, 50), "white").save(data, format="JPEG")
    src = JPEG_PREFIX + b64encode(data.getvalue()).decode("ascii")
    script = Script.model_validate(
        {
            "type": "doc",
            "content": [
                {
                    "type": "table",
                    "content": [
                        {
                            "type": "tableRow",
                            "content": [
                                {
                                    "type": "tableCell",
                                    "attrs": {"align": None, "colspan": 1},
                                    "content": [
                                        {
                                            "type": "paragraph",
                                            "content": [
                                                {
                                                    "type": "text",
                                                    "text": "ශ්‍රී ලංකාව cafe\u0301",
                                                    "marks": [{"type": "bold"}],
                                                },
                                            ],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
                {"type": "image", "attrs": {"src": src}},
                {"type": "image", "attrs": {"src": src}},
            ],
        }
    )
    images = []
    text = script.render(images)
    assert "ශ්‍රී ලංකාව café" in text
    assert text.index("[Student image 1]") < text.index("[Student image 2]")
    assert images == [data.getvalue()] * 2


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "image", "attrs": {"src": JPEG_PREFIX + "AAAA"}},
        {"type": "image", "attrs": {"src": "https://example.org/file.jpg"}},
        {"type": "paragraph", "attrs": {"onclick": "test"}},
        {"type": "table", "content": [{"type": "paragraph"}]},
        {"type": "paragraph", "content": [{"type": "text", "text": "\x00"}]},
    ],
)
def test_booklet_rejects_invalid_content(bad: dict) -> None:
    with pytest.raises(ValidationError):
        Script.model_validate({"type": "doc", "content": [bad]})


def test_answer_booklet_requires_a_complete_paper_and_total_timer() -> None:
    for invalid in [{"question_count": 1}, {"timer_mode": "per_question"}, {"mode": "mcq"}]:
        with pytest.raises(ValidationError):
            Setup.model_validate({"mode": "essay", "paper_id": 1, "booklet": True, **invalid})
