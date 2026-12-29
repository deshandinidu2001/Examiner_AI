"""Page layout corrections checked against the original edition."""

from app.schemas.exam import PaperRegion
from app.schemas.learning import LessonContent, ReaderAsset, ReaderText

SINHALA_GRADE_TEN = "f314bd183912e4afd1581d31779bbbc9010567a743b731a1900cbc05734953cb"

# PDF pages 17–18 contain several small graphics that automatic layout detection
# misses. Coordinates are scaled to 1,000 in the displayed page orientation.
REGIONS = {
    17: (
        (286, 121, 756, 195, "ශබ්ද හා අක්ෂර සඳහා නිදසුන්", "figure"),
        (275, 294, 656, 606, "සිංහල අක්ෂර මාලාව", "table"),
    ),
    18: (
        (210, 128, 724, 160, "කෙටි ස්වර", "table"),
        (219, 288, 729, 322, "දික් ස්වර", "table"),
    ),
}

SECTION_TITLES = {
    16: "ශබ්ද සහ අක්ෂර",
    17: "සිංහල අක්ෂර මාලාව සහ ස්වර",
    18: "කෙටි ස්වර, දික් ස්වර හා ව්‍යංජන",
    19: "වර්ගාක්ෂර, අල්පප්‍රාණ හා මහාප්‍රාණ",
    20: "සඤ්ඤක අක්ෂර සහ අන්තඃස්ථාක්ෂර",
    21: "ඌෂ්මාක්ෂර, අනුස්වාරය හා විසර්ගය",
    22: "අක්ෂර උත්පත්ති ස්ථාන",
    23: "ව්‍යංජන වර්ගීකරණය හා අවබෝධය",
    24: "අවබෝධය හා ලිඛිත අභ්‍යාස",
    25: "ලිඛිත හා ප්‍රායෝගික අභ්‍යාස",
    42: "කන්නන්ගර මහතාගේ පසුබිම",
    43: "පාසල් දිවිය හා මහජන සේවය",
    44: "නිදහස් අධ්‍යාපන ප්‍රතිසංස්කරණ",
    45: "මධ්‍ය මහා විද්‍යාල හා අධ්‍යාපන අවස්ථා",
    46: "අවබෝධය හා ලිඛිත අභ්‍යාස",
    47: "ප්‍රායෝගික අභ්‍යාස හා ආශ්‍රිත ග්‍රන්ථ",
}


def reader_fidelity(content: LessonContent, checksum: str) -> LessonContent:
    if checksum != SINHALA_GRADE_TEN:
        return content
    pages = []
    for page in content.reader:
        items = page.items
        if page.page == 17:
            items = [
                item.model_copy(update={"text": item.text.replace("ස්වර 188", "ස්වර 18")})
                if isinstance(item, ReaderText)
                else item
                for item in items
            ]
        additions = [
            ReaderAsset(
                kind=kind,
                caption=caption,
                region=PaperRegion(left=left, top=top, right=right, bottom=bottom),
            )
            for left, top, right, bottom, caption, kind in REGIONS.get(page.page, ())
        ]
        pages.append(
            page.model_copy(
                update={
                    "title": SECTION_TITLES.get(page.page, page.title),
                    "items": [*items, *additions],
                }
            )
        )
    return content.model_copy(update={"reader": pages})
