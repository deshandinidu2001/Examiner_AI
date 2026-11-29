from io import BytesIO

from PIL import Image, ImageOps
from pydantic import BaseModel

from app.ingest.ocr import OcrEngine
from app.ingest.page_text import score_text

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
TYPES = {"image/png": "PNG", "image/jpeg": "JPEG"}


class ImageRejected(Exception):
    """The student file is not a supported answer image."""


class Transcription(BaseModel):
    text: str
    confidence: float


def transcribe(content: bytes, mime: str, ocr: OcrEngine) -> Transcription:
    if not content or len(content) > MAX_BYTES or mime not in TYPES:
        raise ImageRejected("Upload a PNG or JPEG under 8 MB.")
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format != TYPES[mime] or image.width * image.height > MAX_PIXELS:
                raise ImageRejected("Use a valid image with at most 16 million pixels.")
            gray = ImageOps.exif_transpose(image).convert("L")
            buffer = BytesIO()
            gray.save(buffer, format="PPM")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageRejected("The image could not be read.") from exc
    result = ocr.recognize(buffer.getvalue())
    text = score_text(result.text, "ocr", result.confidence).text
    if not text:
        raise ImageRejected("No readable text was found in this image.")
    if len(text) > 24000:
        raise ImageRejected("The recognized answer is too long.")
    return Transcription(text=text, confidence=result.confidence)
