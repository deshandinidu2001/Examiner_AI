"""Page layout corrections checked against the original edition."""

from app.schemas.exam import PaperRegion
from app.schemas.learning import LessonContent, ReaderAsset

SINHALA_GRADE_TEN = "f314bd183912e4afd1581d31779bbbc9010567a743b731a1900cbc05734953cb"

# PDF pages 17–18 contain several small graphics that automatic layout detection
# misses. Coordinates are scaled to 1,000 in the displayed page orientation.
REGIONS = {
    17: ((286, 121, 756, 195, "ශබ්ද හා අක්ෂර සඳහා නිදසුන්", "figure"),),
    18: (
        (210, 128, 724, 160, "කෙටි ස්වර", "table"),
        (219, 288, 729, 322, "දික් ස්වර", "table"),
    ),
}


def reader_fidelity(content: LessonContent, checksum: str) -> LessonContent:
    if checksum != SINHALA_GRADE_TEN:
        return content
    pages = []
    for page in content.reader:
        additions = [
            ReaderAsset(
                kind=kind,
                caption=caption,
                region=PaperRegion(left=left, top=top, right=right, bottom=bottom),
            )
            for left, top, right, bottom, caption, kind in REGIONS.get(page.page, ())
        ]
        pages.append(
            page.model_copy(update={"items": [*page.items, *additions]}) if additions else page
        )
    return content.model_copy(update={"reader": pages})
