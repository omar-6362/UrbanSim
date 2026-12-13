"""Exercise the release data check without changing the real data."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from shutil import copyfile


def test_data_verifier_rejects_missing_and_changed_bytes(tmp_path):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    executable = scripts / "verify_project_data.py"
    copyfile(Path(__file__).resolve().parents[1] / "Scripts" / executable.name, executable)
    data = tmp_path / "data"
    data.mkdir()
    payload = b"original\n"
    (data / "distribution-v1.json").write_text(
        json.dumps({"files": {"fixture": {
            "data/sample.csv": {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        }}}),
        encoding="utf-8",
    )
    command = [sys.executable, str(executable)]

    missing = subprocess.run(command, capture_output=True, text=True, check=False)
    assert missing.returncode == 1
    assert "missing data/sample.csv" in missing.stderr

    sample = data / "sample.csv"
    sample.write_bytes(b"modified\n")
    changed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert changed.returncode == 1
    assert "SHA-256 differs for data/sample.csv" in changed.stderr

    sample.write_bytes(payload)
    subprocess.run(command, capture_output=True, check=True)
