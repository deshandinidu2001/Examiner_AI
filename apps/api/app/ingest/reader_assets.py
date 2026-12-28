"""Locate original textbook illustrations and ruled tables without rasterizing whole pages."""

from dataclasses import dataclass
from math import ceil, floor
from typing import Literal

import pymupdf

from app.ingest.reader_text import textbook_line
from app.schemas.exam import PaperRegion

# Some Sinhala fonts are drawn as thousands of individual outlines. These pages
# still expose any embedded images, but their glyphs are not useful vector candidates.
MAX_LAYOUT_PATHS = 2500


@dataclass(frozen=True, slots=True)
class PageAsset:
    kind: Literal["figure", "table"]
    bounds: pymupdf.Rect
    rows: list[list[str]] | None = None


def area_overlap(first: pymupdf.Rect, second: pymupdf.Rect) -> float:
    area = first.get_area()
    return (first & second).get_area() / area if area else 0


def page_region(page: pymupdf.Page, bounds: pymupdf.Rect) -> PaperRegion:
    visible = (bounds * page.rotation_matrix) & page.rect
    scale_x, scale_y = 1000 / page.rect.width, 1000 / page.rect.height
    return PaperRegion(
        left=max(0, floor((visible.x0 - page.rect.x0) * scale_x)),
        top=max(0, floor((visible.y0 - page.rect.y0) * scale_y)),
        right=min(1000, ceil((visible.x1 - page.rect.x0) * scale_x)),
        bottom=min(1000, ceil((visible.y1 - page.rect.y0) * scale_y)),
    )


def ruled_tables(page: pymupdf.Page, paths: list[dict], native_text: bool) -> list[PageAsset]:
    horizontal = vertical = 0
    for path in paths:
        for item in path["items"]:
            if item[0] == "re":
                bounds = item[1]
                if bounds.width >= 18 and bounds.height >= 8:
                    horizontal += 2
                    vertical += 2
            if item[0] == "l":
                start, end = item[1:3]
                horizontal += abs(start.y - end.y) < 1 and abs(start.x - end.x) >= 18
                vertical += abs(start.x - end.x) < 1 and abs(start.y - end.y) >= 8
    if min(horizontal, vertical) < 3:
        return []

    assets = []
    for table in page.find_tables(paths=paths, strategy="lines_strict").tables:
        if table.row_count < 2 or table.col_count < 2:
            continue
        # Complex merges and legacy glyphs stay as original crops. A flat HTML
        # table would imply cell boundaries or character mappings we do not have.
        rows = None
        if native_text and all(cell is not None for cell in table.cells):
            cells = [[textbook_line(cell or "") for cell in row] for row in table.extract()]
            if any(cell for row in cells for cell in row):
                rows = cells
        assets.append(PageAsset("table", pymupdf.Rect(table.bbox), rows))
    return assets


def page_assets(page: pymupdf.Page, *, native_text: bool) -> list[PageAsset]:
    frame = page.rect * page.derotation_matrix
    paint = page.get_bboxlog()
    images = [pymupdf.Rect(box) & frame for mode, box in paint if mode == "fill-image"]
    path_count = sum(mode in {"fill-path", "stroke-path"} for mode, _ in paint)
    tables = []
    drawings = []
    if 0 < path_count <= MAX_LAYOUT_PATHS and not page.rotation:
        paths = page.get_drawings()
        tables = ruled_tables(page, paths, native_text)
        drawings = page.cluster_drawings(drawings=paths)
    candidates = []
    for bounds in images + drawings:
        fraction = bounds.get_area() / frame.get_area()
        if bounds.width < 23 or bounds.height < 18 or not 0.006 <= fraction <= 0.79:
            continue
        if bounds in drawings and (
            bounds.width / bounds.height > 12 or bounds.height / bounds.width > 12
        ):
            continue
        if any(area_overlap(bounds, table.bounds) > 0.65 for table in tables):
            continue
        candidates.append(bounds)

    figures = []
    for bounds in sorted(candidates, key=lambda item: -item.get_area()):
        if not any(area_overlap(bounds, figure.bounds) > 0.76 for figure in figures):
            figures.append(PageAsset("figure", bounds))
    return sorted(tables + figures, key=lambda asset: (asset.bounds.y0, asset.bounds.x0))
