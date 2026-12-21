from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.ingest import studio_ai
from app.ingest.blocks import image_region
from app.routers.learning import MaterialState


def test_protect_self_test_inputs(monkeypatch):
    item = studio_ai.Item(
        stem="Which colour?",
        options=["Red", "Blue", "White", "Green"],
        answer=1,
        page=5,
        why="Blue",
    )
    draft = studio_ai.Draft(
        topics=[],
        questions=[
            item,
            item,
            item.model_copy(update={"stem": "Another", "page": 6}),
            item.model_copy(update={"stem": "Unsupported"}),
        ],
        written="Describe",
        solution="Blue",
    )
    results = iter([draft, studio_ai.Verdict(answers=[1, -1])])
    fake = SimpleNamespace(request=lambda *args, **kwargs: next(results))
    monkeypatch.setattr(studio_ai, "gemini_gateway", lambda model: fake)
    result = studio_ai.generate({5: "Blue"}, "පාඩම")
    assert result.questions == [item]


def test_full_scan_is_excluded():
    page = SimpleNamespace(
        rect=SimpleNamespace(width=100, height=100),
        get_image_info=lambda: [{"bbox": (0, 0, 100, 100)}, {"bbox": (20, 20, 60, 50)}],
    )
    assert image_region(page) == dict(left=200, top=200, right=600, bottom=500)


def test_progress_patch_only_writes_edited_fields():
    assert MaterialState(memo="පාඩම").model_dump(exclude_unset=True) == {"memo": "පාඩම"}
    with pytest.raises(ValidationError):
        MaterialState(cards={"x": {"due": 1, "interval": -1}})
