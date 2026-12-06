"""Command-line entry point for project integrity and runtime preflight."""

import argparse
import sys
from pathlib import Path

import data_integrity
from config.settings import settings
from logging_config import setup_logger
from state_store import StateStore


BASE_DIR = Path(__file__).resolve().parent


def _add_project_arguments(parser):
    project = parser.add_mutually_exclusive_group()
    project.add_argument(
        "--project-id",
        help="Project directory name under the repository's projects folder.",
    )
    project.add_argument(
        "--project-dir",
        help="Path to an existing research project directory.",
    )


def build_parser():
    parser = argparse.ArgumentParser(
        description="Manage raw-data integrity and start a project runtime."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    for command, help_text in (
        ("initialize", "Create a project's initial raw-data baseline."),
        ("verify", "Verify raw data against the existing project baseline."),
        ("run", "Verify integrity before preparing the research runtime."),
    ):
        command_parser = commands.add_parser(command, help=help_text)
        _add_project_arguments(command_parser)

    return parser


def _selected_project(project_dir=None, project_id=None):
    try:
        return data_integrity.resolve_project_dir(
            project_dir,
            project_id=project_id,
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return None


def _initialize_state_store(project_dir):
    """Load this project's existing StateStore or initialize it once."""

    store = StateStore(project_dir)
    try:
        return store.load()
    except FileNotFoundError:
        try:
            return store.initialize(research_id=project_dir.name)
        except FileExistsError:
            # Another process may have initialized the same project meanwhile.
            return store.load()


def start_research_runtime(project_dir):
    """Prepare the existing project state after integrity preflight passes."""

    state = _initialize_state_store(project_dir)
    logger = setup_logger()

    print("=" * 45)
    print("AUTONOMOUS AI RESEARCH LAB")
    print("=" * 45)

    logger.info("Research Lab started")
    logger.info(f"Project directory: {project_dir}")
    logger.info(f"Research ID: {state['research_id']}")
    logger.info(f"Environment: {settings.app_env}")
    logger.info("Data Integrity preflight: PASS")
    logger.info("System status: READY")
    print("Data Integrity preflight passed. Runtime is ready.")
    print("No research task was executed; no task or workflow was supplied.")
    return 0


def run_project(project_dir=None, *, project_id=None, workflow_runner=None):
    """Verify project data before allowing runtime startup."""

    selected = _selected_project(project_dir, project_id)
    if selected is None:
        return 1

    if not data_integrity.verify(project_dir=selected):
        print("ERROR: Runtime startup stopped because integrity verification failed.")
        print(
            "If this project has no baseline, create one explicitly with "
            "'initialize' after reviewing its raw data."
        )
        return 1

    runner = (
        workflow_runner
        if workflow_runner is not None
        else start_research_runtime
    )
    try:
        result = runner(selected)
    except Exception as exc:
        print(f"ERROR: Runtime startup failed: {type(exc).__name__}: {exc}")
        return 1

    if isinstance(result, bool):
        return 0 if result else 1
    if result is None:
        return 0
    if isinstance(result, int):
        return result

    print("ERROR: Runtime starter returned an invalid exit status.")
    return 1


def main(argv=None, *, workflow_runner=None):
    arguments = build_parser().parse_args(argv)
    selected = _selected_project(
        project_dir=arguments.project_dir,
        project_id=arguments.project_id,
    )
    if selected is None:
        return 1

    if arguments.command == "initialize":
        return 0 if data_integrity.initialize(project_dir=selected) else 1

    if arguments.command == "verify":
        return 0 if data_integrity.verify(project_dir=selected) else 1

    return run_project(selected, workflow_runner=workflow_runner)


if __name__ == "__main__":
    sys.exit(main())
