"""Reject known restricted inputs, model artifacts and secret files in Git candidates."""
from fnmatch import fnmatch
import subprocess
from pathlib import PurePosixPath

FORBIDDEN = (
    "*.parquet", "*.pt", "*.npz", "*.ubj", "*.dump", "*.sqlite*", "*.db", "*.pem", "*.key",
    "calendar.csv", "sell_prices.csv", "sales_train_*.csv", "lightgbm.txt",
)


def main() -> None:
    paths = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    violations = []
    for file in paths.decode().split("\0"):
        path = PurePosixPath(file)
        if file and (
            set(path.parts).intersection({"data", "curated", "mlflow", "synthetic-demo", "test-results"})
            or any(fnmatch(path.name, pattern) for pattern in FORBIDDEN)
            or path.name.startswith(".env") and path.name != ".env.example"
        ):
            violations.append(file)
    if violations:
        raise SystemExit("Restricted publication paths:\n" + "\n".join(violations))
    print("Publication paths passed")


if __name__ == "__main__":
    main()
