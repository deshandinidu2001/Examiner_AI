from collections.abc import Sequence
from pathlib import Path
from threading import Lock

from app.ingest.bge_m3 import EmbeddingError

MODEL_ID = "BAAI/bge-reranker-v2-m3"
MODEL_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"


class BgeReranker:
    def __init__(self, directory: Path, device: str = "cpu") -> None:
        self.directory = directory
        self.device = device
        self._lock = Lock()
        self._loaded = None

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        with self._lock:
            return self._score(question, passages)

    def _score(self, question: str, passages: Sequence[str]) -> list[float]:
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:
            raise EmbeddingError("Install PyTorch and the index extra for reranking.") from exc
        if not (self.directory / "model.safetensors").is_file():
            raise EmbeddingError(
                f"Download {MODEL_ID} revision {MODEL_REVISION} to {self.directory}."
            )
        if self._loaded is None:
            try:
                tokenizer = AutoTokenizer.from_pretrained(
                    self.directory,
                    local_files_only=True,
                    trust_remote_code=False,
                )
                model = (
                    AutoModelForSequenceClassification.from_pretrained(
                        self.directory,
                        local_files_only=True,
                        trust_remote_code=False,
                        use_safetensors=True,
                        dtype=torch.float16 if self.device == "cuda" else None,
                    )
                    .to(self.device)
                    .eval()
                )
            except (OSError, RuntimeError, ValueError) as exc:
                raise EmbeddingError("The local reranker could not be loaded.") from exc
            self._loaded = tokenizer, model
        tokenizer, model = self._loaded
        scores = []
        for start in range(0, len(passages), 4):
            batch = list(passages[start : start + 4])
            tensors = tokenizer(
                [question] * len(batch),
                batch,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            ).to(self.device)
            with torch.inference_mode():
                logits = model(**tensors).logits
                scores.extend(logits.flatten().float().sigmoid().cpu().tolist())
        return scores
