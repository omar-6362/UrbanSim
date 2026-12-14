"""Verify distributed project files without running the application."""

import hashlib
import json
from pathlib import Path


def check_distribution(root: Path) -> dict[str, tuple[int, int, tuple[str, ...]]]:
    """Return checked, expected and errors per manifest group."""
    root = root.resolve()
    manifest = json.loads((root / "data/distribution-v1.json").read_text(encoding="utf-8"))
    results = {}
    for group, files in manifest["files"].items():
        checked = 0
        errors = []
        for relative_path, expected in files.items():
            try:
                path = (root / relative_path).resolve()
                if not path.is_relative_to(root):
                    errors.append(f"invalid path {relative_path}")
                    continue
                if not path.is_file():
                    errors.append(f"missing {relative_path}")
                    continue
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                checked += 1
                if path.stat().st_size != expected["bytes"] or digest != expected["sha256"]:
                    errors.append(f"size or SHA-256 differs for {relative_path}")
            except OSError as error:
                errors.append(f"{relative_path}: {error}")
        results[group] = checked, len(files), tuple(errors)
    if not results or any(expected == 0 for _, expected, _ in results.values()):
        raise ValueError("Distribution manifest has an empty file inventory.")
    return results


def verify_project_data(root: Path) -> list[str]:
    return [f"{group}: {error}" for group, (_, _, errors) in check_distribution(root).items() for error in errors]
