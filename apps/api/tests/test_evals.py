from evals.runner import offline_report, regression


def test_language_split_and_regression_gate() -> None:
    baseline = offline_report()
    assert {language: row["cases"] for language, row in baseline.items()} == {
        "en": 5, "si": 5, "mixed": 3
    }
    latest = {language: row.copy() for language, row in baseline.items()}
    latest["si"]["recall_at_5"] = 0.8
    latest["mixed"]["grading_mae"] = 0.25
    assert regression(latest, baseline, 0.05) == [
        "si.recall_at_5 regressed by 0.200",
        "mixed.grading_mae regressed by 0.250",
    ]
