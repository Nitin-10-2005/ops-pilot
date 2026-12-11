import hashlib
from pathlib import Path


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify_snapshot(path: Path, expected: str | None) -> None:
    if not expected or sha256(path) != expected:
        raise ValueError("Registered Parquet snapshot failed checksum verification")
