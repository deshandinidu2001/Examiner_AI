import argparse
import csv
import json
from pathlib import Path
from unicodedata import normalize

import regex

from app.voice.audio import SpeechLanguage, whisper


def words(text: str) -> list[str]:
    return regex.findall(r"[\p{L}\p{N}][\p{L}\p{M}\p{N}\u200c\u200d]*",
                         normalize("NFC", text).casefold())


def edits(reference: list[str], hypothesis: list[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for index, original in enumerate(reference, 1):
        current = [index]
        for position, actual in enumerate(hypothesis, 1):
            current.append(min(
                current[-1] + 1, previous[position] + 1,
                previous[position - 1] + (original != actual),
            ))
        previous = current
    return previous[-1]


def evaluate(path: Path) -> dict[str, dict]:
    totals = {lang: {"clips": 0, "words": 0, "edits": 0} for lang in ("en", "si")}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            language: SpeechLanguage = row["language"]
            reference = words(row["reference"])
            if language not in totals or not reference:
                raise ValueError("Each clip needs en or si and a nonempty reference.")
            audio = (path.parent / row["clip"]).resolve()
            prediction = words(whisper().transcribe_input(str(audio), language))
            totals[language]["clips"] += 1
            totals[language]["words"] += len(reference)
            totals[language]["edits"] += edits(reference, prediction)
    return {
        lang: {**row, "wer": row["edits"] / row["words"] if row["words"] else None}
        for lang, row in totals.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure local Whisper word error rate.")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.manifest), indent=2))


if __name__ == "__main__":
    main()
