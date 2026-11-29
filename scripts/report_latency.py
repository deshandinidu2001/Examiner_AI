import argparse
import json
from collections import defaultdict
from collections.abc import Iterable
from math import ceil, isfinite
from pathlib import Path
from statistics import median


def report(lines: Iterable[str]) -> dict[str, dict[str, float | int]]:
    groups: dict[str, list[float]] = defaultdict(list)
    for line in lines:
        _, _, body = line.partition('{"event": "latency",')
        if not body:
            continue
        try:
            entry = json.loads('{"event": "latency",' + body)
            stage, value = entry["stage"], float(entry["latency_ms"])
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(stage, str) and isfinite(value) and value >= 0:
            groups[stage].append(value)
    return {
        stage: {
            "count": len(values),
            "p50_ms": median(values),
            "p95_ms": sorted(values)[ceil(len(values) * 0.95) - 1],
        }
        for stage, values in sorted(groups.items())
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize Examiner AI stage timing logs.")
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    with args.log.open(encoding="utf-8", errors="replace") as lines:
        print(json.dumps(report(lines), indent=2))


if __name__ == "__main__":
    main()
