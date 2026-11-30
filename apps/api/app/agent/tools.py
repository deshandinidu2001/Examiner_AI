from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.agent.tutor import Observation, ToolName, TutorRequest
from app.exam.engine import eligibility
from app.grading.attempts import grade_attempt
from app.ingest.page_text import score_text
from app.llm.provider import StructuredLLM
from app.models import McqOption, Question, Subject, Topic
from app.routers.grading import grading_service
from app.routers.study import study_service
from app.services.practice import GenerationInput, generate_question
from app.services.progress import load_progress


class TutoringTools:
    def __init__(self, engine: Engine, user_id: int, model: StructuredLLM) -> None:
        self.engine = engine
        self.user_id = user_id
        self.model = model

    def execute(
        self,
        name: ToolName,
        query: str,
        request: TutorRequest,
        topic_id: int | None,
    ) -> Observation:
        language = request.language or (
            "si" if score_text(query, "embedded").language == "si" else "en"
        )
        if name == "search_textbook":
            answer = study_service().with_model(self.model).answer(
                request.model_copy(update={"question": query})
            )
            return Observation(text=answer.answer, citations=answer.citations)
        if name == "grade_answer" and request.session_id:
            result = grade_attempt(self.engine, request.session_id, self.user_id, grading_service())
            label = "ලකුණු" if language == "si" else "Marks"
            return Observation(text=f"{label} {result.earned_marks} / {result.possible_marks}")

        with Session(self.engine) as session:
            subject = request.subject_id
            if subject is None and request.subject:
                subject = session.scalar(select(Subject.id).where(Subject.slug == request.subject))
            if name == "get_progress":
                data = load_progress(session, self.user_id)
                known = data.topics
                if subject is not None:
                    allowed = set(
                        session.scalars(select(Topic.id).where(Topic.subject_id == subject))
                    )
                    known = [row for row in known if row.topic_id in allowed]
                if not known:
                    return Observation(
                        text=(
                            "මාතෘකා ප්‍රගතිය බැලීමට පුහුණු වාරයක් සම්පූර්ණ කරන්න."
                            if language == "si"
                            else "Complete a practice session to see topic progress."
                        )
                    )
                title = "වැඩිපුර පුහුණු විය යුතු මාතෘකාව" if language == "si" else "Topic to practise"
                weakest = known[0]
                return Observation(
                    text=f"{title} · {weakest.name} ({weakest.accuracy:.0%})",
                    topic_id=weakest.topic_id,
                )
            if name == "get_question":
                return self.question(session, request, subject, topic_id, language)

        if name == "generate_question" and subject:
            item = generate_question(
                self.engine,
                GenerationInput(subject_id=subject, topic_id=topic_id),
                self.model,
            )
            with Session(self.engine) as session:
                question = session.get(Question, item.question_id)
                if question:
                    return Observation(text=question.text)
        return Observation(
            text=(
                "විෂයක් හෝ භාර දුන් පුහුණු වාරයක් තෝරන්න."
                if language == "si"
                else "Choose a subject or a submitted practice session."
            )
        )

    @staticmethod
    def question(
        session: Session,
        request: TutorRequest,
        subject: int | None,
        topic_id: int | None,
        language: str,
    ) -> Observation:
        statement = select(Question).where(eligibility("full"), Question.language == language)
        if request.question_id:
            statement = statement.where(Question.id == request.question_id)
        if subject:
            statement = statement.where(Question.subject_id == subject)
        if topic_id:
            statement = statement.where(Question.topic_id == topic_id)
        item = session.scalar(statement.order_by(Question.id).limit(1))
        if item is None:
            return Observation(
                text=(
                    "මෙම තේරීමට සුදුසු ප්‍රශ්නයක් නැත."
                    if language == "si"
                    else "There is no eligible question for this selection."
                )
            )
        options = session.execute(
            select(McqOption.label, McqOption.text)
            .where(McqOption.question_id == item.id)
            .order_by(McqOption.position)
        )
        prompt = "\n".join([item.text, *(f"{label} {text}" for label, text in options)])
        return Observation(text=prompt, topic_id=item.topic_id)
