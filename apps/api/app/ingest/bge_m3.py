from collections.abc import Sequence
from hashlib import file_digest
from pathlib import Path
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from app.ingest.textbook_chunks import MAX_TOKENS

MODEL_ID = "BAAI/bge-m3"
MODEL_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
EMBEDDING_PROFILE = f"{MODEL_ID}@{MODEL_REVISION}/cls-l2"
WEIGHTS_HASH = "b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38"
TOKENIZER_HASH = "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08"


class EmbeddingError(Exception):
    """The embedding backend could not produce valid vectors."""


class TextEmbedder(Protocol):
    profile: str

    def offsets(self, text: str) -> Sequence[tuple[int, int]]: ...

    def embed(self, texts: Sequence[str]) -> NDArray[np.float32]: ...


def verify_file(path: Path, expected_hash: str) -> None:
    if not path.is_file():
        raise EmbeddingError(f"Download {MODEL_ID} revision {MODEL_REVISION} to models/bge-m3.")
    with path.open("rb") as model_file:
        if file_digest(model_file, "sha256").hexdigest() != expected_hash:
            raise EmbeddingError(f"The BGE-M3 file {path.name} has the wrong checksum.")


class BgeM3:
    profile = EMBEDDING_PROFILE

    def __init__(self, model_dir: Path, device: str) -> None:
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:
            raise EmbeddingError("Install PyTorch and the project index extra.") from exc

        self.torch = torch
        self.auto_model = AutoModel
        self.model_dir = model_dir
        if device == "cuda" and not torch.cuda.is_available():
            raise EmbeddingError("CUDA is unavailable in this PyTorch installation.")
        self.device = (
            ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
        )
        self.model = None
        verify_file(model_dir / "tokenizer.json", TOKENIZER_HASH)
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_dir, local_files_only=True, trust_remote_code=False, use_fast=True
        )

    def offsets(self, text: str) -> Sequence[tuple[int, int]]:
        output = self.tokenizer(
            text, add_special_tokens=False, return_offsets_mapping=True, truncation=False
        )
        return output["offset_mapping"]

    def forward(self, texts: Sequence[str]) -> NDArray[np.float32]:
        inputs = self.tokenizer(list(texts), padding=True, truncation=False, return_tensors="pt")
        max_input = MAX_TOKENS + self.tokenizer.num_special_tokens_to_add(pair=False)
        if inputs.input_ids.shape[-1] > max_input:
            raise EmbeddingError("A textbook chunk exceeds the model token budget.")
        with self.torch.inference_mode():
            hidden = self.model(**inputs.to(self.device)).last_hidden_state[:, 0].float()
            return self.torch.nn.functional.normalize(hidden, dim=-1).cpu().numpy()

    def embed(self, texts: Sequence[str]) -> NDArray[np.float32]:
        if self.model is None:
            verify_file(self.model_dir / "pytorch_model.bin", WEIGHTS_HASH)
            dtype = self.torch.float16 if self.device == "cuda" else self.torch.float32
            self.model = (
                self.auto_model.from_pretrained(
                    self.model_dir,
                    local_files_only=True,
                    trust_remote_code=False,
                    use_safetensors=False,
                    weights_only=True,
                    dtype=dtype,
                    attn_implementation="sdpa",
                )
                .to(self.device)
                .eval()
            )
        try:
            return self.forward(texts)
        except self.torch.OutOfMemoryError as exc:
            if self.device != "cuda" or len(texts) == 1:
                raise EmbeddingError("BGE-M3 ran out of memory. Choose the CPU device.") from exc
        self.torch.cuda.empty_cache()
        middle = len(texts) // 2
        return np.concatenate((self.embed(texts[:middle]), self.embed(texts[middle:])))
