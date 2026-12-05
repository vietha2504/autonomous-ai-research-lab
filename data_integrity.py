
from pathlib import Path
import hashlib
import json
import sys
from datetime import datetime, timezone

# 1. Locate research data folders
BASE_DIR = Path(__file__).resolve().parent

RAW_DIR = (
    BASE_DIR
    / "projects"
    / "research_template"
    / "03_data"
    / "raw"
)

INTEGRITY_DIR = (
    BASE_DIR
    / "projects"
    / "research_template"
    / "03_data"
    / "metadata"
    / "integrity"
)

MANIFEST_FILE = INTEGRITY_DIR / "raw_manifest.json"


# 2. Calculate SHA-256 for a file
def calculate_sha256(file_path):
    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


# 3. Scan all files in Raw Data
def scan_raw_data():
    records = {}

    for file_path in sorted(RAW_DIR.rglob("*")):
        if file_path.is_file():
            relative_path = file_path.relative_to(RAW_DIR).as_posix()

            records[relative_path] = {
                "sha256": calculate_sha256(file_path),
                "size_bytes": file_path.stat().st_size
            }

    return records


# 4. Register the initial baseline
def initialize():
    if MANIFEST_FILE.exists():
        print("ERROR: A baseline already exists.")
        print("The existing baseline will not be overwritten.")
        return

    records = scan_raw_data()

    if not records:
        print("ERROR: Raw Data is empty. No baseline was created.")
        return

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": "SHA-256",
        "files": records
    }

    INTEGRITY_DIR.mkdir(parents=True, exist_ok=True)

    MANIFEST_FILE.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8"
    )

    print("Initial baseline created successfully.")
    print(f"Number of registered files: {len(records)}")
    print(f"Manifest: {MANIFEST_FILE}")


# 5. Verify current data against the baseline
def verify():
    if not MANIFEST_FILE.exists():
        print("ERROR: No baseline found.")
        print("Run initialize first.")
        return

    manifest = json.loads(
        MANIFEST_FILE.read_text(encoding="utf-8")
    )

    original = manifest["files"]
    current = scan_raw_data()

    added = sorted(set(current) - set(original))
    deleted = sorted(set(original) - set(current))

    modified = sorted(
        name for name in set(original) & set(current)
        if original[name]["sha256"] != current[name]["sha256"]
    )

    if not added and not deleted and not modified:
        print("PASS: No changes detected.")
        return

    print("WARNING: Changes detected in Raw Data.")

    for name in added:
        print(f"ADDED: {name}")

    for name in modified:
        print(f"MODIFIED: {name}")

    for name in deleted:
        print(f"MISSING: {name}")

    print("The original baseline has NOT been updated.")


# 6. Select the requested operation
if __name__ == "__main__":
    if not RAW_DIR.exists():
        print(f"ERROR: Raw Data folder not found: {RAW_DIR}")
        sys.exit(1)

    if len(sys.argv) != 2 or sys.argv[1] not in {
        "initialize", "verify"
    }:
        print("Usage:")
        print("python data_integrity.py initialize")
        print("python data_integrity.py verify")
        sys.exit(1)

    if sys.argv[1] == "initialize":
        initialize()
    else:
        verify()
