from decimal import Decimal

from app.grading.essay import EssayGrade, PointResult
from experiments.finetune.compare import evaluate
from experiments.finetune.data import partition, prepare


def test_reviewed_sinhala_cases_keep_evidence_and_split_by_question() -> None:
    evidence = "ජලය බඳුනක ගබඩා කරයි."
    grade = EssayGrade(
        awarded=Decimal(1), possible=Decimal(1), model_answer=evidence,
        points=[PointResult(
            position=1, text="ජලය ගබඩා කිරීම", possible=Decimal(1),
            awarded=Decimal(1), evidence=evidence,
        )],
    )
    question = "ජලය තබන්නේ කොහේද?"
    first = prepare(question, evidence, grade)
    duplicate = prepare(f" {question} ", evidence, grade)
    second = prepare("ජලය ආරක්ෂා කරන්නේ කෙසේද?", evidence, grade)
    assert first is not None and duplicate is not None and second is not None
    train, test = partition([first, duplicate, second])
    assert {row.group for row in train}.isdisjoint(row.group for row in test)
    assert evaluate(test, lambda case: case.completion[0]["content"])["si"]["mae"] == 0
    failure = evaluate(test, lambda case: "invalid")["si"]
    assert failure["invalid_outputs"] == len(test)
    assert failure["mae"] == 1
