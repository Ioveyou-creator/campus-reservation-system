"""CLI helper to initialize TiDB Cloud schema and seed data."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import initialize_database


def main() -> None:
    counts = initialize_database(seed_if_empty=True)
    print("TiDB Cloud initialization succeeded!")
    for table, count in counts.items():
        print(f"  - {table}: {count} rows")


if __name__ == "__main__":
    main()
