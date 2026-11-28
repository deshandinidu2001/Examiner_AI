import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from os import environ
from subprocess import SubprocessError, run
from sys import platform
from typing import Protocol

OCR_DPI = 220
OCR_LANGUAGES = "sin+eng"
OCR_TIMEOUT_SECONDS = 90
CREATION_FLAGS = subprocess.CREATE_NO_WINDOW if platform == "win32" else 0


class OcrError(Exception):
    """OCR could not return a result."""


@dataclass(frozen=True, slots=True)
class OcrText:
    text: str
    confidence: float


class OcrEngine(Protocol):
    profile: str

    def recognize(self, image: bytes, *, adaptive: bool = False) -> OcrText: ...


def tsv_text(tsv: str) -> OcrText:
    lines: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    confidence_sum = 0.0
    characters = 0
    for line in tsv.splitlines():
        columns = line.split("\t", 11)
        if len(columns) != 12 or columns[0] != "5" or not (word := columns[11].strip()):
            continue
        try:
            score = float(columns[10])
        except ValueError as exc:
            raise OcrError("Tesseract returned malformed TSV.") from exc
        if not 0 <= score <= 100:
            raise OcrError("Tesseract returned an invalid word confidence.")
        key = (columns[2], columns[3], columns[4])
        lines[key].append(word)
        characters += len(word)
        confidence_sum += score * len(word)
    return OcrText(
        "\n".join(" ".join(words) for words in lines.values()),
        confidence_sum / (100 * characters) if characters else 0.0,
    )


class Tesseract:
    def __init__(self, executable: str) -> None:
        self.executable = executable
        try:
            version = (
                run(
                    [executable, "--version"],
                    capture_output=True,
                    check=True,
                    timeout=10,
                    creationflags=CREATION_FLAGS,
                )
                .stdout.decode()
                .splitlines()[0]
            )
            languages = (
                run(
                    [executable, "--list-langs"],
                    capture_output=True,
                    check=True,
                    timeout=10,
                    creationflags=CREATION_FLAGS,
                )
                .stdout.decode(errors="replace")
                .splitlines()
            )
        except (OSError, SubprocessError, IndexError) as exc:
            raise OcrError("Install Tesseract 5 and put it on PATH or pass --tesseract.") from exc
        major = re.match(r"^tesseract v?(\d+)\.", version)
        if major is None or int(major[1]) < 5:
            raise OcrError("Adaptive thresholding requires Tesseract 5 or later.")
        if not {"sin", "eng"}.issubset(line.strip() for line in languages):
            raise OcrError("Install Tesseract's sin and eng language packs before extraction.")
        # Change the version prefix when the page or OCR scoring rules change.
        self.profile = f"v2 | {version} | {OCR_LANGUAGES} | {OCR_DPI} dpi"
        self.environment = {**environ, "OMP_THREAD_LIMIT": "1"}

    def recognize(self, image: bytes, *, adaptive: bool = False) -> OcrText:
        arguments = [
            self.executable,
            "stdin",
            "stdout",
            "-l",
            OCR_LANGUAGES,
            "--psm",
            "3",
            "--dpi",
            str(OCR_DPI),
        ]
        if adaptive:
            arguments.extend(["-c", "thresholding_method=1"])
        try:
            process = run(
                [*arguments, "tsv"],
                input=image,
                capture_output=True,
                check=True,
                env=self.environment,
                timeout=OCR_TIMEOUT_SECONDS,
                creationflags=CREATION_FLAGS,
            )
        except (OSError, SubprocessError) as exc:
            raise OcrError("Tesseract failed to read a page.") from exc
        return tsv_text(process.stdout.decode("utf-8", errors="replace"))
