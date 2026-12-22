from base64 import b64decode
from io import BytesIO
from typing import Literal, Self
from unicodedata import normalize

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

JPEG_PREFIX = "data:image/jpeg;base64,"
MAX_SCRIPT = 8_000_000
CHILDREN = {
    "doc": {"paragraph", "table", "image"},
    "paragraph": {"text", "hardBreak"},
    "table": {"tableRow"},
    "tableRow": {"tableCell", "tableHeader"},
    "tableCell": {"paragraph", "image"},
    "tableHeader": {"paragraph", "image"},
}


class Bold(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["bold"]


class Attributes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    src: str | None = Field(None, max_length=2_000_000)
    alt: str | None = Field(None, max_length=100)
    title: None = None
    width: None = None
    height: None = None
    colspan: int = Field(1, ge=1, le=12)
    rowspan: int = Field(1, ge=1, le=50)
    colwidth: None = None
    align: None = None


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal[
        "doc",
        "paragraph",
        "text",
        "hardBreak",
        "table",
        "tableRow",
        "tableHeader",
        "tableCell",
        "image",
    ]
    content: list["Node"] = Field(default_factory=list, max_length=2000)
    text: str | None = Field(None, min_length=1, max_length=80000)
    marks: list[Bold] = Field(default_factory=list, max_length=1)
    attrs: Attributes | None = None

    @model_validator(mode="after")
    def validate_node(self) -> Self:
        if any(child.type not in CHILDREN.get(self.type, ()) for child in self.content):
            raise ValueError("Invalid document structure.")
        if self.type in CHILDREN and self.type != "paragraph" and not self.content:
            raise ValueError("Missing document content.")
        if (self.type == "text") != (self.text is not None):
            raise ValueError("Invalid text node.")
        if self.text:
            if "\x00" in self.text:
                raise ValueError("Invalid character.")
            self.text = normalize("NFC", self.text)
        if self.type == "image":
            if not self.attrs or not (self.attrs.src or "").startswith(JPEG_PREFIX):
                raise ValueError("Only embedded JPEGs are allowed.")
        elif self.attrs and (self.attrs.src or self.type not in {"tableCell", "tableHeader"}):
            raise ValueError("Invalid attributes.")
        return self

    def render(self, images: list[bytes]) -> str:
        if self.type == "image":
            assert self.attrs and self.attrs.src
            images.append(b64decode(self.attrs.src[len(JPEG_PREFIX) :], validate=True))
            return f"\n[Student image {len(images)}]\n"
        if self.text:
            return self.text
        suffix = {
            "paragraph": "\n",
            "hardBreak": "\n",
            "tableCell": " | ",
            "tableHeader": " | ",
            "tableRow": "\n",
        }.get(self.type, "")
        body = "".join(child.render(images) for child in self.content)
        return (body.strip() if self.type in {"tableCell", "tableHeader"} else body) + suffix


class Script(Node):
    type: Literal["doc"]

    @model_validator(mode="after")
    def limits(self) -> Self:
        if len(self.model_dump_json(exclude_unset=True).encode()) > MAX_SCRIPT:
            raise ValueError("The answer booklet is too large.")
        images = []
        if len(self.render(images)) > 80000 or len(images) > 28:
            raise ValueError("Too many images or characters.")
        for image in images:
            try:
                with Image.open(BytesIO(image), formats=["JPEG"]) as source:
                    if source.width * source.height > 4_000_000:
                        raise ValueError("Image too large.")
                    source.verify()
            except (Image.DecompressionBombError, OSError) as exc:
                raise ValueError("Invalid embedded JPEG.") from exc
        return self


class ReviewPoint(BaseModel):
    number: PositiveInt
    scheme_page: PositiveInt
    awarded: float = Field(ge=0, le=200)
    possible: float = Field(gt=0, le=200)
    feedback: str = Field(min_length=1, max_length=1600)


class ScriptReview(BaseModel):
    questions: list[ReviewPoint]
    note: str = Field(max_length=1200)


class Booklet(BaseModel):
    section: Literal["part_ii", "written", "whole"] = "part_ii"
    subject: str
    count: int
    start_page: int
    pages: dict[int, int]
    maps: list[int]
    scheme_start: int
    review: ScriptReview | None = None
