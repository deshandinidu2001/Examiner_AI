from fractions import Fraction
from math import asin, cos, radians, sin, sqrt
from re import fullmatch
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.routers.exam import Actor, Clock, Store
from app.services.billing import require_plus

router = APIRouter(prefix="/skills", tags=["skills"])
Track = Literal["math", "science", "history"]


class Drill(BaseModel):
    prompt: tuple[str, str]
    labels: list[tuple[str, str]] = Field(default_factory=list)
    options: list[tuple[str, str]] = Field(default_factory=list)
    count: int = 1


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: list[str] = Field(default_factory=list, max_length=3)
    latitude: float | None = Field(default=None, ge=5.7, le=10.1)
    longitude: float | None = Field(default=None, ge=79.3, le=82.1)


class Score(BaseModel):
    points: list[bool]
    solution: list[str]
    distance: int | None = None
    target: tuple[float, float] | None = None


MATH = (
    ("Solve 3x + 7 = 22.", "3x + 7 = 22 විසඳන්න.", ("15", "5")),
    ("Solve 4x − 9 = 15.", "4x − 9 = 15 විසඳන්න.", ("24", "6")),
    ("Solve 5x + 8 = 23.", "5x + 8 = 23 විසඳන්න.", ("15", "3")),
)
SCIENCE = (
    ("Label a simple circuit.", "සරල පරිපථය නම් කරන්න.", ("cell", "lamp", "switch")),
    ("Label a leaf cross-section.", "පත්‍ර හරස්කඩ නම් කරන්න.", ("cuticle", "palisade", "stoma")),
    ("Label a plant cell.", "ශාක සෛලය නම් කරන්න.", ("wall", "vacuole", "nucleus")),
)
TERMS = {
    "cell": ("Cell", "කෝෂය"), "lamp": ("Lamp", "බල්බය"), "switch": ("Switch", "ස්විචය"),
    "wire": ("Wire", "සන්නායකය"), "cuticle": ("Cuticle", "උච්චර්මය"),
    "palisade": ("Palisade layer", "ස්තම්භාකාර ස්තරය"), "stoma": ("Stoma", "පූටිකාව"),
    "root": ("Root hair", "මූල කේශය"), "wall": ("Cell wall", "සෛල බිත්තිය"),
    "vacuole": ("Vacuole", "රික්තකය"), "nucleus": ("Nucleus", "න්‍යෂ්ටිය"),
    "axon": ("Axon", "අක්සනය"),
}
MAPS = (
    ("Anuradhapura", "අනුරාධපුරය", (8.3333, 80.4)),
    ("Polonnaruwa", "පොළොන්නරුව", (7.9158, 81.002)),
    ("Sigiriya", "සීගිරිය", (7.957, 80.761)),
    ("Kandy", "මහනුවර", (7.2936, 80.64)),
    ("Galle", "ගාල්ල", (6.0281, 80.216)),
)


def drill_index(track: Track, item: int, engine: Store, user: Actor, now: Clock) -> int:
    size = len(MAPS) if track == "history" else len(MATH)
    if not 0 <= item < size:
        raise HTTPException(404, "Exercise unavailable.")
    if item:
        with Session(engine) as db:
            require_plus(db, user.id, now)
    return size


@router.get("/{track}")
def show_drill(track: Track, item: int, engine: Store, user: Actor, now: Clock) -> Drill:
    size = drill_index(track, item, engine, user, now)
    if track == "history":
        name, si, _ = MAPS[item]
        return Drill(prompt=(f"Mark {name} on the map.", f"{si} සිතියමේ ලකුණු කරන්න."), count=size)
    if track == "math":
        en, si, _ = MATH[item]
        return Drill(prompt=(en, si), count=size, labels=[
            ("Right side after isolating the x term", "x පදය වෙන් කළ පසු දකුණු පස"),
            ("Value of x", "x හි අගය"),
        ])
    en, si, keys = SCIENCE[item]
    options = [key for key in TERMS if key in {*keys, ("wire", "root", "axon")[item]}]
    return Drill(prompt=(en, si), count=size, options=[TERMS[key] for key in sorted(options)],
                 labels=[(c, c) for c in "ABC"])


def number_matches(source: str, target: str) -> bool:
    candidate = source.strip().replace("−", "-")
    if not fullmatch(r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|[0-9]{1,12}/[0-9]{1,12})", candidate):
        return False
    try:
        return Fraction(candidate) == Fraction(target)
    except (ValueError, ZeroDivisionError):
        return False


@router.post("/{track}")
def mark_drill(
    track: Track, change: Answer, engine: Store, user: Actor, now: Clock,
    item: int = Query(ge=0, le=10),
) -> Score:
    drill_index(track, item, engine, user, now)
    if track == "history":
        if change.latitude is None or change.longitude is None:
            raise HTTPException(422, "Place a pin before checking the answer.")
        lat, lon = MAPS[item][2]
        a = sin(radians(change.latitude - lat) / 2) ** 2 + (
            cos(radians(lat)) * cos(radians(change.latitude))
            * sin(radians(change.longitude - lon) / 2) ** 2
        )
        distance = 12742 * asin(min(1.0, sqrt(a)))
        return Score(points=[distance <= 22], solution=[], distance=round(distance),
                     target=(lat, lon))
    required = 2 if track == "math" else 3
    if len(change.values) != required or any(len(value) > 100 for value in change.values):
        raise HTTPException(422, "Answer each part before checking the exercise.")
    if track == "math":
        answers = MATH[item][2]
        points = [number_matches(v, a) for v, a in zip(change.values, answers, strict=True)]
        return Score(points=points, solution=list(answers))
    answers = [TERMS[key][0] for key in SCIENCE[item][2]]
    return Score(points=[v == a for v, a in zip(change.values, answers, strict=True)],
                 solution=answers)
