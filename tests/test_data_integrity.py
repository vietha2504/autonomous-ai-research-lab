"""Behavior tests for project-scoped raw-data integrity baselines."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import data_integrity


class ProjectDataIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.projects_dir = self.root / "projects"
        self.projects_dir.mkdir()
        project_root_patch = patch.object(
            data_integrity, "PROJECTS_DIR", self.projects_dir
        )
        project_root_patch.start()
        self.addCleanup(project_root_patch.stop)

    def make_project(self, project_id):
        project = self.projects_dir / project_id
        raw_dir = project / "03_data" / "raw"
        raw_dir.mkdir(parents=True)
        return project, raw_dir

    def output_of(self, operation, *args, **kwargs):
        output = StringIO()
        with redirect_stdout(output):
            result = operation(*args, **kwargs)
        return result, output.getvalue()

    def test_projects_keep_independent_manifests_and_data(self):
        project_a, raw_a = self.make_project("project_a")
        project_b, raw_b = self.make_project("project_b")
        (raw_a / "shared.csv").write_text("project A", encoding="utf-8")
        (raw_b / "shared.csv").write_text("project B", encoding="utf-8")

        self.assertTrue(data_integrity.initialize(project_id="project_a"))
        manifest_a = project_a / "03_data" / "metadata" / "integrity" / "raw_manifest.json"
        manifest_b = project_b / "03_data" / "metadata" / "integrity" / "raw_manifest.json"
        baseline_a = manifest_a.read_bytes()

        result, output = self.output_of(data_integrity.verify, project_id="project_b")
        self.assertFalse(result)
        self.assertIn("No baseline", output)
        self.assertFalse(manifest_b.exists())

        self.assertTrue(data_integrity.initialize(project_dir=project_b))
        self.assertTrue(data_integrity.verify(project_id="project_a"))
        self.assertTrue(data_integrity.verify(project_dir=project_b))
        self.assertEqual(manifest_a.read_bytes(), baseline_a)

    def test_verify_reports_added_modified_and_deleted_files(self):
        _, raw_dir = self.make_project("changes")
        (raw_dir / "modified.txt").write_text("before", encoding="utf-8")
        (raw_dir / "deleted.txt").write_text("remove", encoding="utf-8")
        self.assertTrue(data_integrity.initialize(project_id="changes"))

        (raw_dir / "modified.txt").write_text("after", encoding="utf-8")
        (raw_dir / "deleted.txt").unlink()
        (raw_dir / "added.txt").write_text("new", encoding="utf-8")

        result, output = self.output_of(data_integrity.verify, project_id="changes")

        self.assertFalse(result)
        self.assertIn("ADDED: added.txt", output)
        self.assertIn("MODIFIED: modified.txt", output)
        self.assertIn("MISSING: deleted.txt", output)
        self.assertIn("NOT been updated", output)

    def test_initialize_never_overwrites_existing_manifest(self):
        project, raw_dir = self.make_project("baseline")
        (raw_dir / "data.txt").write_text("original", encoding="utf-8")
        self.assertTrue(data_integrity.initialize(project_id="baseline"))
        manifest = project / "03_data" / "metadata" / "integrity" / "raw_manifest.json"
        original_bytes = manifest.read_bytes()

        (raw_dir / "data.txt").write_text("changed", encoding="utf-8")
        result, output = self.output_of(data_integrity.initialize, project_id="baseline")

        self.assertFalse(result)
        self.assertIn("will not be overwritten", output)
        self.assertEqual(manifest.read_bytes(), original_bytes)

    def test_rejects_invalid_project_paths_and_external_symlinks(self):
        project, _ = self.make_project("safe")
        outside, _ = self.make_project("outside")

        for project_id in ("../outside", "nested/project", ""):
            with self.subTest(project_id=project_id):
                result, output = self.output_of(
                    data_integrity.initialize, project_id=project_id
                )
                self.assertFalse(result)
                self.assertIn("ERROR", output)

        result, output = self.output_of(
            data_integrity.initialize, project_dir=project / "missing"
        )
        self.assertFalse(result)
        self.assertIn("not found", output)

        linked_raw = project / "03_data" / "raw"
        linked_raw.rmdir()
        try:
            linked_raw.symlink_to(outside / "03_data" / "raw", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            if sys.platform != "win32":
                self.skipTest(f"Directory symlinks are unavailable: {exc}")
            result = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(linked_raw),
                 str(outside / "03_data" / "raw")],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                self.skipTest(
                    "Neither directory symlinks nor junctions are available: "
                    f"{result.stderr or result.stdout or exc}"
                )

        result, output = self.output_of(
            data_integrity.initialize, project_id="safe"
        )
        self.assertFalse(result)
        self.assertIn("escapes the selected project", output)
        self.assertFalse(
            (outside / "03_data" / "metadata" / "integrity" / "raw_manifest.json").exists()
        )

    def test_legacy_no_argument_calls_use_default_project(self):
        project = self.projects_dir / "research_template"
        raw_dir = project / "03_data" / "raw"
        raw_dir.mkdir(parents=True)
        (raw_dir / "legacy.txt").write_text("legacy", encoding="utf-8")

        with patch.object(data_integrity, "PROJECTS_DIR", self.projects_dir), patch.object(
            data_integrity, "DEFAULT_PROJECT_DIR", project
        ):
            self.assertTrue(data_integrity.initialize())
            self.assertTrue(data_integrity.verify())

        manifest = project / "03_data" / "metadata" / "integrity" / "raw_manifest.json"
        self.assertIn("legacy.txt", json.loads(manifest.read_text(encoding="utf-8"))["files"])


if __name__ == "__main__":
    unittest.main()
