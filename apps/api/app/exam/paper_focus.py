"""Read locally reviewed question regions keyed by source PDF checksum."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, PositiveInt, TypeAdapter, ValidationError

from app.schemas.exam import PaperRegion

FOCUS_FILE = Path("data/mcq-focus.json")
Regions = Annotated[list[PaperRegion], Field(min_length=1, max_length=6)]
FocusIndex = dict[str, dict[PositiveInt, dict[PositiveInt, Regions]]]
FOCUS_ADAPTER = TypeAdapter(FocusIndex)


@lru_cache(maxsize=1)
def read_index(path: Path, modified_at: int) -> FocusIndex:
    return FOCUS_ADAPTER.validate_json(path.read_bytes())


def question_focus() -> FocusIndex:
    try:
        return read_index(FOCUS_FILE.resolve(), FOCUS_FILE.stat().st_mtime_ns)
    except (OSError, ValidationError):
        return {}
