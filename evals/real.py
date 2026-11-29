import os
from decimal import Decimal
from math import isfinite
from pathlib import Path
from statistics import mean

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.exam import Attempt, Grade, SessionAnswer
from app.services.auth import auth_engine
from evals.runner import LANGUAGES


async def ragas_report(cases: list[dict]) -> dict[str, dict]:
    from openai import AsyncOpenAI
    from ragas.embeddings.base import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, Faithfulness

    samples: dict[str, list[tuple[float, float]]] = {lang: [] for lang in LANGUAGES}
    async with AsyncOpenAI(timeout=90) as client:
        judge = llm_factory(os.environ["EVAL_JUDGE_MODEL"], client=client)
        embeddings = embedding_factory(
            "openai", model=os.environ["EVAL_EMBEDDING_MODEL"], client=client
        )
        faithfulness = Faithfulness(llm=judge)
        relevancy = AnswerRelevancy(llm=judge, embeddings=embeddings)
        for row in cases:
            question, context = row["question"], row["passage"]
            completion = await client.chat.completions.create(
                model=os.environ["EVAL_ANSWER_MODEL"],
                messages=[
                    {"role": "system", "content": "Answer using only the supplied passage."},
                    {"role": "user", "content": f"{context}\n\n{question}"},
                ],
            )
            response = completion.choices[0].message.content or ""
            faith = await faithfulness.ascore(
                user_input=question, response=response, retrieved_contexts=[context]
            )
            relevant = await relevancy.ascore(user_input=question, response=response)
            samples[row["language"]].append((faith.value, relevant.value))
    return {
        language: {
            "ragas_cases": len(scores),
            "ragas_faithfulness": valid_mean([faith for faith, _ in scores]),
            "ragas_relevancy": valid_mean([relevant for _, relevant in scores]),
        }
        for language, scores in samples.items()
    }


def valid_mean(values: list[float]) -> float | None:
    valid = [value for value in values if isfinite(value)]
    return mean(valid) if valid else None


def human_report(path: Path) -> dict[str, dict]:
    import pandas as pd
    from sklearn.metrics import cohen_kappa_score, mean_absolute_error

    marks: dict[str, list[tuple[Decimal, Decimal]]] = {lang: [] for lang in LANGUAGES}
    rows = pd.read_csv(path, dtype=str, keep_default_na=False)
    if rows["case_id"].duplicated().any():
        raise ValueError("Case IDs must be unique.")
    if not rows.empty:
        with Session(auth_engine()) as db:
            for row in rows.itertuples(index=False):
                expected, possible = Decimal(row.human_awarded_marks), Decimal(row.possible_marks)
                if (
                    row.language not in marks
                    or not expected.is_finite()
                    or not possible.is_finite()
                    or not 0 <= expected <= possible
                    or possible <= 0
                ):
                    raise ValueError("Check the CSV languages and mark ranges.")
                grade = db.scalar(
                    select(Grade)
                    .join(Attempt)
                    .join(SessionAnswer, Grade.session_answer_id == SessionAnswer.id)
                    .where(
                        Attempt.session_id == int(row.session_id),
                        SessionAnswer.question_id == int(row.question_id),
                    )
                )
                if grade is None or grade.possible_marks != possible:
                    raise ValueError("Each CSV row must match a stored grade and mark total.")
                marks[row.language].append((expected, grade.awarded_marks))
    report = {}
    for language, samples in marks.items():
        expected_marks = [float(expected) for expected, _ in samples]
        graded_marks = [float(graded) for _, graded in samples]
        agreement = None
        if len({mark for pair in samples for mark in pair}) > 1:
            agreement = float(cohen_kappa_score(
                [str(a.normalize()) for a, _ in samples], [str(b.normalize()) for _, b in samples]
            ))
        report[language] = {
            "human_cases": len(samples),
            "human_mae": mean_absolute_error(expected_marks, graded_marks) if samples else None,
            "human_cohen_kappa": agreement,
        }
    return report
