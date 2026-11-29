from collections import deque
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Literal, Protocol
from unicodedata import normalize

import numpy as np
from pydantic_settings import BaseSettings, SettingsConfigDict

RATE = 16000
FRAME_BYTES = 1024
MAX_FRAMES = 625
SILENCE_FRAMES = 18
SpeechLanguage = Literal["en", "si"]


class VoiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    voice_enabled: bool = False
    voice_whisper_model: Path = Path("models/whisper")
    voice_device: Literal["cpu", "cuda"] = "cpu"


class Detector(Protocol):
    def speaking(self, pcm: bytes) -> bool: ...


class Recognizer(Protocol):
    def transcribe(self, pcm: bytes, language: SpeechLanguage) -> str: ...


def waveform(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768


class SileroDetector:
    def __init__(self) -> None:
        from silero_vad import load_silero_vad

        self.model = load_silero_vad(onnx=True)

    def speaking(self, pcm: bytes) -> bool:
        import torch

        return self.model(torch.from_numpy(waveform(pcm)), RATE).item() >= 0.5


class WhisperRecognizer:
    def __init__(self, path: Path, device: str) -> None:
        from faster_whisper import WhisperModel

        if not path.is_dir():
            raise OSError("The configured Whisper model directory does not exist.")
        self.model = WhisperModel(str(path), device=device, compute_type="int8")

    def transcribe(self, pcm: bytes, language: SpeechLanguage) -> str:
        return self.transcribe_input(waveform(pcm), language)

    def transcribe_input(self, audio: np.ndarray | str, language: SpeechLanguage) -> str:
        segments, _ = self.model.transcribe(
            audio, language=language, vad_filter=False, condition_on_previous_text=False,
        )
        return normalize("NFC", " ".join(item.text.strip() for item in segments))


@cache
def whisper() -> WhisperRecognizer:
    settings = VoiceSettings()
    return WhisperRecognizer(settings.voice_whisper_model, settings.voice_device)


@dataclass(frozen=True, slots=True)
class Boundary:
    started: bool = False
    audio: bytes | None = None


class Segments:
    def __init__(self, detector: Detector) -> None:
        self.detector = detector
        self.pre_roll: deque[bytes] = deque(maxlen=5)
        self.active: list[bytes] = []
        self.quiet = 0

    def push(self, pcm: bytes) -> Boundary:
        if len(pcm) != FRAME_BYTES:
            raise ValueError("Send 512 signed PCM16 samples per frame.")
        talking = self.detector.speaking(pcm)
        if not self.active:
            self.pre_roll.append(pcm)
            if not talking:
                return Boundary()
            self.active.extend(self.pre_roll)
            self.pre_roll.clear()
            return Boundary(started=True)
        self.active.append(pcm)
        self.quiet = 0 if talking else self.quiet + 1
        if self.quiet < SILENCE_FRAMES and len(self.active) < MAX_FRAMES:
            return Boundary()
        audio = b"".join(self.active)
        self.active.clear()
        self.quiet = 0
        return Boundary(audio=audio)
