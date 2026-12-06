"""Command-line entry point for project integrity and runtime preflight."""

import argparse
import json
import sys
from pathlib import Path

from agents import (
    CentralOrchestrator,
    DataAnalysisAgent,
    LiteratureReviewAgent,
    ResearchCriticAgent,
)
import data_integrity
from config.settings import settings
from execution_engine import ExecutionEngine
from logging_config import setup_logger
from providers import AIClient, GeminiProvider, ProviderManager, UsageTracker
from research_runtime import ResearchRuntime
from state_store import StateStore
from task_manager import TaskManager
from verification_engine import VerificationEngine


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
        ("run", "Verify integrity before running a research task."),
    ):
        command_parser = commands.add_parser(command, help=help_text)
        _add_project_arguments(command_parser)
        if command == "run":
            command_parser.add_argument(
                "--task-file",
                required=True,
                help="JSON file containing one ResearchRuntime task.",
            )
            command_parser.add_argument(
                "--agent-id",
                required=True,
                choices=(
                    "literature_review_agent",
                    "data_analysis_agent",
                ),
                help="Registered research agent to execute.",
            )
            command_parser.add_argument(
                "--model",
                required=True,
                help="Gemini model name used by the selected agent and critic.",
            )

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


def start_research_runtime(project_dir, task_file, agent_id, model):
    """Run one task through the existing ResearchRuntime after preflight."""

    task_path = Path(task_file).expanduser().resolve()
    with task_path.open("r", encoding="utf-8") as task_stream:
        task = json.load(task_stream)
    if not isinstance(task, dict):
        raise ValueError("Task JSON must contain an object.")

    _initialize_state_store(project_dir)
    ai_client = AIClient(
        ProviderManager(GeminiProvider()),
        usage_tracker=UsageTracker(),
    )
    orchestrator = CentralOrchestrator()
    orchestrator.register_agent(LiteratureReviewAgent(ai_client, model))
    orchestrator.register_agent(DataAnalysisAgent(ai_client, model))
    orchestrator.register_agent(ResearchCriticAgent(ai_client, model))
    task_manager = TaskManager(project_dir)
    runtime = ResearchRuntime(
        task_manager,
        ExecutionEngine(orchestrator),
        VerificationEngine(orchestrator),
    )
    result = runtime.run_task(agent_id, task)
    logger = setup_logger()

    logger.info("Research Lab started")
    logger.info(f"Project directory: {project_dir}")
    logger.info(f"Research task ID: {result['task_id']}")
    logger.info(f"Research task status: {result['status']}")
    logger.info(f"Environment: {settings.app_env}")
    logger.info("Data Integrity preflight: PASS")
    print(
        f"Research task {result['task_id']} finished with status "
        f"{result['status']}; human review is required."
    )
    return 0


def run_project(
    project_dir=None,
    *,
    project_id=None,
    task_file=None,
    agent_id=None,
    model=None,
    workflow_runner=None,
):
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

    runner = workflow_runner or (
        lambda selected_project: start_research_runtime(
            selected_project, task_file, agent_id, model
        )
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

    return run_project(
        selected,
        task_file=arguments.task_file,
        agent_id=arguments.agent_id,
        model=arguments.model,
        workflow_runner=workflow_runner,
    )


if __name__ == "__main__":
    sys.exit(main())
