"""Behavior tests for the CLI integrity preflight."""

import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

import data_integrity
import main


class MainIntegrityPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.projects_dir = Path(self.temp_dir.name) / "projects"
        self.projects_dir.mkdir()
        self.project_root_patch = patch.object(
            data_integrity, "PROJECTS_DIR", self.projects_dir
        )
        self.project_root_patch.start()
        self.addCleanup(self.project_root_patch.stop)
        self.default_dir_patch = patch.object(
            data_integrity,
            "DEFAULT_PROJECT_DIR",
            self.projects_dir / data_integrity.DEFAULT_PROJECT_ID,
        )
        self.default_dir_patch.start()
        self.addCleanup(self.default_dir_patch.stop)

    def make_project(self, project_id, *, with_raw_file=True):
        project_dir = self.projects_dir / project_id
        raw_dir = project_dir / "03_data" / "raw"
        raw_dir.mkdir(parents=True)
        if with_raw_file:
            (raw_dir / "source.csv").write_text("value\n1\n", encoding="utf-8")
        return project_dir, raw_dir

    def capture_main(self, argv, **kwargs):
        output = StringIO()
        with redirect_stdout(output):
            result = main.main(argv, **kwargs)
        return result, output.getvalue()

    def test_initialize_and_verify_cli_use_the_selected_project(self):
        project_dir, _ = self.make_project("selected")
        manifest = (
            project_dir / "03_data" / "metadata" / "integrity" / "raw_manifest.json"
        )

        self.assertEqual(
            main.main(["initialize", "--project-id", "selected"]), 0
        )
        original = manifest.read_bytes()
        self.assertEqual(
            main.main(["verify", "--project-dir", str(project_dir)]), 0
        )
        self.assertEqual(
            main.main(["initialize", "--project-id", "selected"]), 1
        )
        self.assertEqual(manifest.read_bytes(), original)

    def test_run_does_not_call_workflow_when_baseline_is_missing(self):
        project_dir, _ = self.make_project("missing_baseline")
        workflow_runner = Mock(return_value=0)

        result, output = self.capture_main(
            [
                "run", "--project-dir", str(project_dir),
                "--task-file", "task.json",
                "--agent-id", "literature_review_agent",
                "--model", "gemini-test-model",
            ],
            workflow_runner=workflow_runner,
        )

        self.assertEqual(result, 1)
        self.assertIn("No baseline", output)
        self.assertIn("initialize", output)
        workflow_runner.assert_not_called()

    def test_run_does_not_call_workflow_when_data_has_changed(self):
        project_dir, raw_dir = self.make_project("changed")
        self.assertTrue(data_integrity.initialize(project_dir=project_dir))
        (raw_dir / "extra.csv").write_text("new\n", encoding="utf-8")
        workflow_runner = Mock(return_value=0)

        result, output = self.capture_main(
            [
                "run", "--project-dir", str(project_dir),
                "--task-file", "task.json",
                "--agent-id", "literature_review_agent",
                "--model", "gemini-test-model",
            ],
            workflow_runner=workflow_runner,
        )

        self.assertEqual(result, 1)
        self.assertIn("ADDED: extra.csv", output)
        workflow_runner.assert_not_called()

    def test_run_calls_workflow_only_after_successful_verification(self):
        project_dir, _ = self.make_project("verified")
        self.assertTrue(data_integrity.initialize(project_dir=project_dir))
        workflow_runner = Mock(return_value=0)

        result, output = self.capture_main(
            [
                "run", "--project-id", "verified",
                "--task-file", "task.json",
                "--agent-id", "literature_review_agent",
                "--model", "gemini-test-model",
            ],
            workflow_runner=workflow_runner,
        )

        self.assertEqual(result, 0)
        self.assertIn("No changes detected", output)
        workflow_runner.assert_called_once_with(project_dir.resolve())

    def test_run_propagates_workflow_failure_exit_code(self):
        project_dir, _ = self.make_project("runner_failure")
        self.assertTrue(data_integrity.initialize(project_dir=project_dir))

        result, _ = self.capture_main(
            [
                "run", "--project-id", "runner_failure",
                "--task-file", "task.json",
                "--agent-id", "literature_review_agent",
                "--model", "gemini-test-model",
            ],
            workflow_runner=lambda _: False,
        )

        self.assertEqual(result, 1)

    def test_sample_project_without_baseline_stops_without_creating_one(self):
        project_dir = self.projects_dir / data_integrity.DEFAULT_PROJECT_ID
        project_dir.mkdir()
        workflow_runner = Mock(return_value=0)

        result, output = self.capture_main(
            [
                "run", "--task-file", "task.json",
                "--agent-id", "literature_review_agent",
                "--model", "gemini-test-model",
            ], workflow_runner=workflow_runner
        )

        self.assertEqual(result, 1)
        self.assertIn("No baseline", output)
        self.assertFalse(
            (project_dir / "03_data" / "metadata" / "integrity" / "raw_manifest.json").exists()
        )
        self.assertFalse((project_dir / "state.json").exists())
        workflow_runner.assert_not_called()

    def test_cli_run_invokes_existing_research_runtime_after_preflight(self):
        project_dir, _ = self.make_project("runtime")
        self.assertTrue(data_integrity.initialize(project_dir=project_dir))

        with patch("main.start_research_runtime", return_value=0) as runtime:
            result, output = self.capture_main(
                [
                    "run",
                    "--project-dir",
                    str(project_dir),
                    "--task-file",
                    "task.json",
                    "--agent-id",
                    "literature_review_agent",
                    "--model",
                    "gemini-test-model",
                ]
            )

        self.assertEqual(result, 0)
        self.assertIn("No changes detected", output)
        runtime.assert_called_once_with(
            project_dir.resolve(), "task.json", "literature_review_agent", "gemini-test-model"
        )


if __name__ == "__main__":
    unittest.main()
