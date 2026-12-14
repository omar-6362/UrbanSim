"""Check that the installed M4 inputs and archived M6 results match the originals."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from urbansim.project_data import verify_project_data


def main() -> int:
    try:
        errors = verify_project_data(ROOT)
    except (OSError, ValueError, KeyError, TypeError) as error:
        errors = [str(error)]
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print("See docs/REPRODUCIBILITY.md for data setup.", file=sys.stderr)
        return 1
    print("Original M4 and M6 files match data/distribution-v1.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
