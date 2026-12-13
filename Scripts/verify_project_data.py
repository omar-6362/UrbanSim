"""Check that the installed M4 inputs and archived M6 results match the originals."""

import hashlib
import json
import sys
from pathlib import Path


def verify_project_data(root: Path) -> list[str]:
    manifest = json.loads((root / "data/distribution-v1.json").read_text(encoding="utf-8"))
    errors = []
    for group, files in manifest["files"].items():
        for relative_path, expected in files.items():
            path = root / relative_path
            if not path.is_file():
                errors.append(f"{group}: missing {relative_path}")
                continue

            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if path.stat().st_size != expected["bytes"] or digest != expected["sha256"]:
                errors.append(f"{group}: size or SHA-256 differs for {relative_path}")
    return errors


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    errors = verify_project_data(root)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print("See docs/REPRODUCIBILITY.md for data setup.", file=sys.stderr)
        return 1
    print("Original M4 and M6 files match data/distribution-v1.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
