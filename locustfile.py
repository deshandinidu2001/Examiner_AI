from secrets import token_urlsafe
from typing import Any
from uuid import uuid4

from locust import HttpUser, between, task
from locust.exception import StopUser


class DemoStudent(HttpUser):
    wait_time = between(2, 4)

    def on_start(self) -> None:
        reply = self.client.post("/api/auth/register", json={
            "email": f"load-{uuid4().hex}@example.com", "password": token_urlsafe(24)
        })
        if not reply.ok:
            raise StopUser
        self.client.headers["Authorization"] = f"Bearer {reply.json()['access_token']}"
        subjects = self.client.get("/api/subjects")
        if not subjects.ok:
            raise StopUser
        self.subject = next(
            (row["id"] for row in subjects.json() if row["slug"] == "demo-water"), None
        )
        if self.subject is None:
            raise StopUser
        papers = self.client.get("/api/exam/papers")
        if not papers.ok:
            raise StopUser
        self.paper = next((
            row["id"] for row in papers.json()
            if row["subject_id"] == self.subject and row["type"] == "mcq"
        ), None)
        if self.paper is None:
            raise StopUser
        self.asks = 0

    @task(1)
    def cited_study(self) -> None:
        if self.asks >= 20:
            return
        self.asks += 1
        self.stream_study({"question": "How is rainwater stored in the garden?", "language": "en"})

    def stream_study(self, question: dict[str, Any]) -> None:
        with self.client.post(
            "/api/ask", json={"subject": "demo-water", **question}, catch_response=True
        ) as response:
            complete = "event: done" in response.text and "event: error" not in response.text
            if response.ok and not complete:
                response.failure("Study stream did not complete.")

    @task(4)
    def timed_practice(self) -> None:
        created = self.client.post("/api/sessions", json={
            "mode": "mcq", "paper_id": self.paper, "question_count": 1, "total_seconds": 60,
        })
        if not created.ok:
            return
        session = created.json()
        session_id = session["id"]
        question = session["questions"][0]
        self.client.put(
            f"/api/sessions/{session_id}/answers/{question['id']}",
            json={"option_id": question["options"][0]["id"], "flagged": True},
            name="/api/sessions/:id/answers/:qid",
        )
        self.client.post(f"/api/sessions/{session_id}/submit", name="/api/sessions/:id/submit")
        self.client.get(f"/api/sessions/{session_id}/result", name="/api/sessions/:id/result")
