import argparse
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from statistics import mean
from typing import Any

from pydantic import ValidationError

from app.grading.essay import Judgment
from app.guardrails.policy import blocked
from evals.runner import LANGUAGES, kappa
from experiments.finetune.data import Case, private_path, read
from experiments.finetune.train import tracking


def award(case: Case, output: str) -> float | None:
    try:
        judgment = Judgment.model_validate_json(output)
    except ValidationError:
        return None
    payload = json.loads(case.prompt[-1]["content"])
    marks = {row["position"]: float(row["marks"]) for row in payload["rubric"]}
    counts = Counter(row.position for row in judgment.points)
    earned = sum(
        marks.get(row.position, 0.0) for row in judgment.points
        if counts[row.position] == 1 and row.met and row.evidence
        and row.evidence in payload["answer"] and not blocked(row.evidence)
    )
    return min(case.possible, earned)


def evaluate(cases: list[Case], complete: Callable[[Case], str]) -> dict[str, dict]:
    observations: dict[str, list[tuple[float, float | None]]] = {lang: [] for lang in LANGUAGES}
    for case in cases:
        observations[case.language].append((case.awarded, award(case, complete(case))))
    report = {}
    for language, samples in observations.items():
        expected = [reference for reference, _ in samples]
        scored = [score if score is not None else 0.0 for _, score in samples]
        report[language] = {
            "cases": len(samples),
            "invalid_outputs": sum(score is None for _, score in samples),
            "mae": mean(abs(a - b) for a, b in zip(expected, scored, strict=True))
            if samples else None,
            "kappa": kappa(expected, scored),
        }
    return report


def generate(model: Any, tokenizer: Any, case: Case) -> str:
    import torch

    tensors = tokenizer.apply_chat_template(
        case.prompt, tokenize=True, add_generation_prompt=True,
        return_tensors="pt", return_dict=True,
    ).to(model.device)
    with torch.inference_mode():
        result = model.generate(**tensors, do_sample=False, max_new_tokens=512)
    return tokenizer.decode(result[0][tensors["input_ids"].shape[1]:], skip_special_tokens=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare prompting and LoRA on held-out rows.")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, default=Path("output/finetune/adapter"))
    parser.add_argument("--held-out", type=Path, default=Path("data/finetune/held-out.jsonl"))
    parser.add_argument("--train", type=Path, default=Path("data/finetune/train.jsonl"))
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    adapter = private_path(args.adapter, "output")
    test, train = read(args.held_out), read(args.train)
    if not test or not train or ({row.group for row in test} & {row.group for row in train}):
        parser.error("The train and held-out question groups must be nonempty and disjoint.")

    import mlflow
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(args.base), local_files_only=True)
    base = AutoModelForCausalLM.from_pretrained(str(args.base), local_files_only=True)
    model = PeftModel.from_pretrained(base, str(adapter), local_files_only=True)
    model.to(args.device).eval()
    with model.disable_adapter():
        baseline = evaluate(test, lambda case: generate(model, tokenizer, case))
    tuned = evaluate(test, lambda case: generate(model, tokenizer, case))
    report = {"base_prompt": baseline, "lora": tuned}
    tracking(adapter.parent)
    with mlflow.start_run(run_name="held-out comparison"):
        for system, languages in report.items():
            for language, scores in languages.items():
                mlflow.log_metrics({
                    f"{system}.{language}.{key}": value
                    for key, value in scores.items() if value is not None
                })
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
