"""Check staged and working tree sizes and keep private inputs out of Git."""

import stat
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
RAW_DATA_IN_GIT = "no"
RAW_SUBJECTS = {"history", "science"}
MAX_FILE_BYTES = 50_000_000


def git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        input=stdin,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def staged_entries(repo: Path) -> list[tuple[bytes, PurePosixPath]]:
    entries = []
    for record in git(repo, "ls-files", "--stage", "-z").split(b"\0"):
        if record:
            metadata, path = record.split(b"\t", 1)
            mode, object_id, _ = metadata.split()
            if mode != b"160000":  # A Git submodule records a commit, not a file blob.
                entries.append((object_id, PurePosixPath(path.decode("utf-8", "surrogateescape"))))
    return entries


def staged_sizes(repo: Path, object_ids: set[bytes]) -> dict[bytes, int]:
    if not object_ids:
        return {}

    output = git(
        repo,
        "cat-file",
        "--batch-check=%(objectname) %(objecttype) %(objectsize)",
        stdin=b"\n".join(sorted(object_ids)) + b"\n",
    )
    sizes = {}
    for line in output.splitlines():
        object_id, kind, size = line.split()
        if kind == b"blob":
            sizes[object_id] = int(size)
    return sizes


def working_size(path: Path) -> int:
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return 0
    return info.st_size if stat.S_ISREG(info.st_mode) else 0


def violations(repo: Path) -> list[str]:
    entries = staged_entries(repo)
    sizes = staged_sizes(repo, {object_id for object_id, _ in entries})
    failures = set()
    for object_id, path in entries:
        name = path.name.casefold()
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            failures.add(f"{path}: tracked dotenv file")
        if (
            RAW_DATA_IN_GIT == "no"
            and len(path.parts) > 1
            and path.parts[0].casefold() in RAW_SUBJECTS
        ):
            failures.add(f"{path}: tracked raw subject data")

        size = max(sizes[object_id], working_size(repo.joinpath(*path.parts)))
        if size > MAX_FILE_BYTES:
            failures.add(f"{path}: {size:,} bytes exceeds the {MAX_FILE_BYTES:,}-byte limit")
    return sorted(failures)


def main() -> int:
    try:
        failures = violations(ROOT)
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as exc:
        print(f"Could not verify repository hygiene: {exc}")
        return 1

    if failures:
        print("Repository hygiene failed:")
        for failure in failures:
            print(f"  {failure}")
        return 1

    print("Repository hygiene passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
