from collections.abc import Iterator
from threading import Event

from fastapi.testclient import TestClient

from app.main import app
from app.routers import voice
from app.schemas.study import StudyAnswer
from app.voice.audio import FRAME_BYTES, SILENCE_FRAMES
from scripts.voice_wer import edits, words


class Detector:
    def speaking(self, pcm: bytes) -> bool:
        return bool(pcm[0])


class Whisper:
    def transcribe(self, pcm: bytes, language: str) -> str:
        assert len(pcm) % FRAME_BYTES == 0
        assert language == "si"
        return "ජලය ගබඩා කරන්නේ කෙසේද?"


def websocket_fixture(monkeypatch) -> Iterator:
    monkeypatch.setenv("VOICE_ENABLED", "true")
    monkeypatch.setattr(voice, "authorize", lambda token: 4 if token == "test" else 0)
    monkeypatch.setattr(voice, "SileroDetector", Detector)
    monkeypatch.setattr(voice, "whisper", Whisper)
    monkeypatch.setattr(voice, "answer", lambda *args: StudyAnswer(
        answer="ජලය ටැංකියක ගබඩා කරයි.", language="si", citations=[], refused=False,
    ))
    return TestClient(app).websocket_connect("/voice", headers={"Origin": "http://localhost:3000"})


def test_voice_starts_and_sends_sinhala_transcript_and_answer(monkeypatch) -> None:
    with websocket_fixture(monkeypatch) as socket:
        socket.send_json({"type": "start", "token": "test", "language": "si"})
        assert socket.receive_json() == {"type": "ready"}
        socket.send_bytes(b"\x01" * FRAME_BYTES)
        assert socket.receive_json() == {"type": "speech"}
        for _ in range(SILENCE_FRAMES):
            socket.send_bytes(bytes(FRAME_BYTES))
        assert socket.receive_json() == {
            "type": "transcript", "text": "ජලය ගබඩා කරන්නේ කෙසේද?"
        }
        assert socket.receive_json() == {"type": "citations", "items": []}
        assert socket.receive_json() == {"type": "delta", "text": "ජලය ටැංකියක ගබඩා කරයි."}
        assert socket.receive_json() == {"type": "done"}


def test_sinhala_wer_normalizes_marks_and_ignores_punctuation() -> None:
    reference = words("ජලය, ගබඩා කරයි.")
    assert len(reference) == 3
    assert edits(reference, words("ජලය ගබඩා කරයි!")) == 0
    assert edits(reference, words("ජලය කරයි")) == 1


def test_voice_barge_in_stops_delivery_of_an_in_flight_answer(monkeypatch) -> None:
    release = Event()
    calls = 0

    def response(*args: object) -> StudyAnswer:
        nonlocal calls
        calls += 1
        first = calls == 1
        if first:
            release.wait(3)
        return StudyAnswer(
            answer="පළමු පිළිතුර" if first else "දෙවන පිළිතුර",
            language="si", citations=[], refused=False,
        )

    try:
        with websocket_fixture(monkeypatch) as socket:
            monkeypatch.setattr(voice, "answer", response)
            socket.send_json({"type": "start", "token": "test", "language": "si"})
            assert socket.receive_json()["type"] == "ready"
            for _ in range(2):
                socket.send_bytes(b"\x01" * FRAME_BYTES)
                assert socket.receive_json()["type"] == "speech"
                for _ in range(SILENCE_FRAMES):
                    socket.send_bytes(bytes(FRAME_BYTES))
                assert socket.receive_json()["type"] == "transcript"
            assert socket.receive_json()["type"] == "citations"
            assert socket.receive_json()["text"] == "දෙවන පිළිතුර"
            assert socket.receive_json()["type"] == "done"
    finally:
        release.set()
