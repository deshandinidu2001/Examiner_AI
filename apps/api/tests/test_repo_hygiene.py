from pathlib import Path

import pytest

from scripts import check_repo_hygiene as hygiene


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    hygiene.git(tmp_path, "init", "--quiet")
    return tmp_path


def track(repo: Path, name: str, content: bytes = b"synthetic") -> Path:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    hygiene.git(repo, "add", "--force", "--", name)
    return path


def test_accepts_env_template_and_sinhala_source(repo: Path) -> None:
    track(repo, ".env.example")
    track(repo, "Sinhala sample.txt", "ශ්‍රී ලංකාව".encode())

    assert hygiene.violations(repo) == []


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("History/2023/paper.pdf", "tracked raw subject data"),
        ("Science/book.pdf", "tracked raw subject data"),
        ("apps/api/.env", "tracked dotenv file"),
        ("apps/web/.env.local", "tracked dotenv file"),
    ],
)
def test_rejects_private_inputs(repo: Path, path: str, reason: str) -> None:
    track(repo, path)

    assert hygiene.violations(repo) == [f"{path}: {reason}"]


def test_checks_both_staged_and_working_sizes(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hygiene, "MAX_FILE_BYTES", 8)
    staged_large = track(repo, "staged.bin", b"123456789")
    staged_large.write_bytes(b"12345678")
    working_large = track(repo, "working.bin", b"12345678")
    working_large.write_bytes(b"123456789")
    track(repo, "at-limit.bin", b"12345678")

    assert hygiene.violations(repo) == [
        "staged.bin: 9 bytes exceeds the 8-byte limit",
        "working.bin: 9 bytes exceeds the 8-byte limit",
    ]
