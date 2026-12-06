"""Create and verify project-local SHA-256 baselines for raw research data."""

import argparse
import hashlib
import json
import re
import sys

from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = BASE_DIR / "projects"
DEFAULT_PROJECT_ID = "research_template"
DEFAULT_PROJECT_DIR = PROJECTS_DIR / DEFAULT_PROJECT_ID

# Backward-compatible paths for callers that used the old module constants.
RAW_DIR = DEFAULT_PROJECT_DIR / "03_data" / "raw"
INTEGRITY_DIR = (
    DEFAULT_PROJECT_DIR / "03_data" / "metadata" / "integrity"
)
MANIFEST_FILE = INTEGRITY_DIR / "raw_manifest.json"


def _resolve_project_dir(project_dir=None, project_id=None):
    """Resolve an existing project directory, rejecting unsafe project IDs."""

    if project_dir is not None and project_id is not None:
        raise ValueError("Specify either project_dir or project_id, not both.")

    if project_id is not None:
        if (
            not isinstance(project_id, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", project_id)
        ):
            raise ValueError("Project ID must be a single safe directory name.")

        projects_root = PROJECTS_DIR.resolve()
        candidate = projects_root / project_id
        if candidate.is_symlink():
            raise ValueError("Project ID cannot refer to a symbolic link.")
        resolved = candidate.resolve()

        if resolved != candidate or resolved.parent != projects_root:
            raise ValueError("Project ID resolves outside the projects directory.")
    elif project_dir is None:
        resolved = DEFAULT_PROJECT_DIR.resolve()
    else:
        try:
            resolved = Path(project_dir).expanduser().resolve()
        except (OSError, RuntimeError, TypeError) as exc:
            raise ValueError(f"Invalid project directory: {project_dir}") from exc

    if not resolved.exists():
        raise FileNotFoundError(f"Project directory not found: {resolved}")
    if not resolved.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {resolved}")

    return resolved


def resolve_project_dir(project_dir=None, *, project_id=None):
    """Resolve a project using the same safety checks as integrity operations."""

    return _resolve_project_dir(project_dir, project_id)


def _project_paths(project_dir=None, project_id=None):
    """Return this project's raw-data, integrity, and manifest paths."""

    project = resolve_project_dir(project_dir, project_id=project_id)
    raw_dir = project / "03_data" / "raw"
    integrity_dir = project / "03_data" / "metadata" / "integrity"
    manifest_file = integrity_dir / "raw_manifest.json"

    # Refuse project layouts whose symlinks redirect reads or writes elsewhere.
    for path, label in ((raw_dir, "Raw-data path"), (manifest_file, "Manifest path")):
        try:
            path.resolve().relative_to(project)
        except (RuntimeError, ValueError) as exc:
            raise ValueError(f"{label} escapes the selected project directory.") from exc

    return project, raw_dir, integrity_dir, manifest_file


def calculate_sha256(file_path):
    """Calculate a file's SHA-256 hash in bounded-size chunks."""

    sha256 = hashlib.sha256()

    with Path(file_path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def scan_raw_data(raw_dir=RAW_DIR):
    """Return SHA-256 records for files under one project's raw-data folder."""

    try:
        raw_dir = Path(raw_dir).resolve()
    except (OSError, RuntimeError, TypeError) as exc:
        raise ValueError(f"Invalid raw-data directory: {raw_dir}") from exc

    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw-data directory not found: {raw_dir}")
    if not raw_dir.is_dir():
        raise NotADirectoryError(f"Raw-data path is not a directory: {raw_dir}")

    records = {}

    for file_path in sorted(raw_dir.rglob("*")):
        if file_path.is_symlink():
            raise ValueError(f"Symlinks are not allowed in raw data: {file_path}")
        if file_path.is_file():
            relative_path = file_path.relative_to(raw_dir).as_posix()
            records[relative_path] = {
                "sha256": calculate_sha256(file_path),
                "size_bytes": file_path.stat().st_size
            }

    return records


def initialize(project_dir=None, *, project_id=None):
    """Create a baseline for one project without replacing an existing one."""

    try:
        _, raw_dir, integrity_dir, manifest_file = _project_paths(
            project_dir, project_id
        )

        if manifest_file.exists():
            print("ERROR: A baseline already exists.")
            print("The existing baseline will not be overwritten.")
            return False

        records = scan_raw_data(raw_dir)
        if not records:
            print("ERROR: Raw Data is empty. No baseline was created.")
            return False

        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "algorithm": "SHA-256",
            "files": records
        }

        integrity_dir.mkdir(parents=True, exist_ok=True)
        # Exclusive creation protects an existing baseline even if two
        # initializations race after the earlier existence check.
        with manifest_file.open("x", encoding="utf-8") as file:
            json.dump(manifest, file, ensure_ascii=False, indent=4)
            file.write("\n")

        print("Initial baseline created successfully.")
        print(f"Number of registered files: {len(records)}")
        print(f"Manifest: {manifest_file}")
        return True

    except FileExistsError:
        print("ERROR: A baseline already exists.")
        print("The existing baseline will not be overwritten.")
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}")

    return False


def _load_manifest(manifest_file):
    """Load and validate the minimal manifest structure used by verify."""

    try:
        with manifest_file.open("r", encoding="utf-8") as file:
            manifest = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Manifest contains invalid JSON: {manifest_file}") from exc

    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise ValueError(f"Manifest has an invalid structure: {manifest_file}")

    for name, record in manifest["files"].items():
        if (
            not isinstance(name, str)
            or not isinstance(record, dict)
            or not isinstance(record.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
        ):
            raise ValueError(f"Manifest contains an invalid file record: {name}")

    return manifest


def verify(project_dir=None, *, project_id=None):
    """Compare one project's raw data with its unchanged baseline."""

    try:
        _, raw_dir, _, manifest_file = _project_paths(project_dir, project_id)

        if not manifest_file.is_file():
            print("ERROR: No baseline found for this project.")
            print("Run initialize for the same project first.")
            return False

        manifest = _load_manifest(manifest_file)
        original = manifest["files"]
        current = scan_raw_data(raw_dir)

    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}")
        return False

    added = sorted(set(current) - set(original))
    deleted = sorted(set(original) - set(current))
    modified = sorted(
        name for name in set(original) & set(current)
        if original[name]["sha256"] != current[name]["sha256"]
    )

    if not added and not deleted and not modified:
        print("PASS: No changes detected.")
        print(f"Manifest: {manifest_file}")
        return True

    print("WARNING: Changes detected in Raw Data.")

    for name in added:
        print(f"ADDED: {name}")
    for name in modified:
        print(f"MODIFIED: {name}")
    for name in deleted:
        print(f"MISSING: {name}")

    print("The original baseline has NOT been updated.")
    return False


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Initialize or verify a project's raw-data SHA-256 baseline."
    )
    parser.add_argument("operation", choices={"initialize", "verify"})
    project = parser.add_mutually_exclusive_group()
    project.add_argument(
        "--project-dir",
        help="Path to an existing project directory."
    )
    project.add_argument(
        "--project-id",
        help="Single project directory name under the repository's projects folder."
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    arguments = _parse_args()
    operation = initialize if arguments.operation == "initialize" else verify
    success = operation(
        project_dir=arguments.project_dir,
        project_id=arguments.project_id
    )
    sys.exit(0 if success else 1)
