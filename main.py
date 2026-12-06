"""Command-line entry point for project integrity and research workflows."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from agents import (
    CentralOrchestrator,
    DataAnalysisAgent,
    LiteratureReviewAgent,
    ResearchCriticAgent,
)
import data_integrity
from config.settings import settings
from execution_engine import ExecutionEngine
from governance import GovernanceGate
from literature_search import CrossrefClient, CrossrefSearchError
from logging_config import setup_logger
from providers import AIClient, GeminiProvider, ProviderManager, UsageTracker
from research_runtime import ResearchRuntime
from state_store import StateStore
from task_manager import TaskManager
from verification_engine import VerificationEngine


BASE_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = BASE_DIR / "projects"


def resolve_project(project_id):
    """Resolve an existing project ID without following project symlinks."""
    if (
        not isinstance(project_id, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", project_id)
    ):
        raise ValueError("Project ID must be a safe single directory name.")
    root = PROJECTS_DIR.resolve()
    candidate = root / project_id
    if candidate.is_symlink():
        raise ValueError("Project ID cannot refer to a symbolic link.")
    project = candidate.resolve()
    if project.parent != root:
        raise ValueError("Project directory must be directly inside projects/.")
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    return project


def _create_project_path(project_dir, relative_path):
    """Create a project-local directory, rejecting symlink escapes."""
    current = project_dir
    for part in Path(relative_path).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Project output path cannot contain symlinks: {current}")
        current.mkdir(exist_ok=True)
        try:
            current.resolve().relative_to(project_dir)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError("Literature output path escapes its project.") from exc
    return current


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _ensure_state_store(project_dir, project_id):
    store = StateStore(project_dir)
    try:
        store.load()
    except FileNotFoundError:
        try:
            store.initialize(research_id=project_id)
        except FileExistsError:
            store.load()
    return store


def run_literature_review(
    *, project_id, question, data_classification, model, limit=10,
    external_ai_authorized=False, privacy_basis_confirmed=False, crossref_client=None,
):
    """Search Crossref, persist source records, then use the existing runtime."""
    project_dir = resolve_project(project_id)
    GovernanceGate.authorize(
        data_classification,
        external_ai_authorized=external_ai_authorized,
        privacy_basis_confirmed=privacy_basis_confirmed,
    )
    client = crossref_client or CrossrefClient()
    search = client.search(question, rows=limit)
    run_id = uuid4().hex
    run_dir = _create_project_path(
        project_dir, Path("03_data") / "metadata" / "literature_reviews" / run_id
    )
    search_record_path = run_dir / "search.json"
    abstracts = sum(record.get("evidence_basis") == "abstract" for record in search["records"])
    metadata_only = len(search["records"]) - abstracts
    search_record = {
        **search,
        "run_id": run_id,
        "evidence_scope": "Crossref metadata and supplied abstracts; no full text accessed or reviewed.",
        "evidence_access": {
            "abstract_level_records": abstracts,
            "metadata_only_records": metadata_only,
            "full_text_accessed_records": 0,
            "full_text_reviewed_records": 0,
            "provisional": True,
            "systematic_review": False,
        },
        "audit_trail": [{
            "timestamp": search["searched_at"],
            "event": "crossref_search_completed",
            "provider": search["provider"],
            "record_count": len(search["records"]),
        }],
    }
    _write_json(search_record_path, search_record)

    if not search["records"]:
        print(f"No Crossref records found. Search saved: {search_record_path}")
        return 1
    if not settings.google_api_key:
        print(
            "Crossref search succeeded and source records were saved, but AI "
            "analysis did not run: GOOGLE_API_KEY is not configured."
        )
        print(f"Search record: {search_record_path}")
        return 2

    store = _ensure_state_store(project_dir, project_id)
    ai_client = AIClient(ProviderManager(GeminiProvider()))
    orchestrator = CentralOrchestrator()
    orchestrator.register_agent(LiteratureReviewAgent(ai_client, model))
    orchestrator.register_agent(ResearchCriticAgent(ai_client, model))
    runtime = ResearchRuntime(
        TaskManager(project_dir, store=store), ExecutionEngine(orchestrator),
        VerificationEngine(orchestrator),
    )
    literature_search = {
        "run_id": run_id, "provider": search["provider"],
        "search_query": search["search_query"], "searched_at": search["searched_at"],
        "requested_rows": search["requested_rows"],
        "total_results_reported": search["total_results_reported"],
        "record_count": len(search["records"]),
        "evidence_access": search_record["evidence_access"],
        "evidence_scope": search_record["evidence_scope"],
        "systematic_review": False,
        "search_record_path": search_record_path.relative_to(project_dir).as_posix(),
    }
    task = {
        "title": f"Literature review: {question.strip()}",
        "research_question": question.strip(),
        "instructions": (
            "Return an evidence map and structured interdisciplinary analysis, "
            "not manuscript prose in this workflow. Cover themes, theoretical "
            "frameworks, methods, findings, limitations, and possible research "
            "gaps. Do not assume Economics is the topic or that quantitative "
            "methods are superior. Fit methods to the question and evidence. "
            "Attach valid source IDs to substantive claims; mark unsupported or "
            "uncertain claims as needing validation. Do not infer results from "
            "metadata or claim a comprehensive review from this search."
        ),
        "literature_search": literature_search,
        "sources": search["records"],
        "data_classification": data_classification,
        "external_ai_authorized": external_ai_authorized,
        "privacy_basis_confirmed": privacy_basis_confirmed,
        "priority": "normal",
    }
    task_result = runtime.run_task("literature_review_agent", task)
    result_file = run_dir / "analysis.json"
    _write_json(result_file, {
        "task_id": task_result["task_id"], "status": task_result["status"],
        "search_record_path": literature_search["search_record_path"],
        "outputs": task_result["outputs"],
        "audit_trail": [{
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": "literature_review_result_saved",
            "task_id": task_result["task_id"], "search_run_id": run_id,
            "human_review_required": True,
        }],
    })
    print(f"Research task: {task_result['task_id']}")
    print(f"Task status: {task_result['status']}")
    print(f"Sources found: {len(search['records'])}")
    print(f"Search record: {search_record_path}")
    print(f"Analysis result: {result_file}")
    print("Crossref search is limited and provisional; full text was not reviewed.")
    print("Research Critic review is included; it is not independent fact verification.")
    return 0 if task_result["status"] == "requires_review" else 1


def show_literature_result(project_id, task_id):
    project_dir = resolve_project(project_id)
    state = StateStore(project_dir).load()
    task = state["tasks"].get(task_id)
    if task is None:
        raise KeyError(f"Research task not found: {task_id}")
    print(json.dumps(task, ensure_ascii=False, indent=2))
    return 0


def _add_project_arguments(parser):
    project = parser.add_mutually_exclusive_group()
    project.add_argument("--project-id", help="Project ID under projects/.")
    project.add_argument("--project-dir", help="Path to an existing research project.")


def build_parser():
    parser = argparse.ArgumentParser(description="Autonomous AI Research Lab")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("initialize", "Create a project's initial raw-data baseline."),
        ("verify", "Verify raw data against the existing project baseline."),
        ("run", "Verify data integrity before running a research task."),
    ):
        sub = commands.add_parser(command, help=help_text)
        _add_project_arguments(sub)
        if command == "run":
            sub.add_argument("--task-file", required=True)
            sub.add_argument("--agent-id", required=True, choices=("literature_review_agent", "data_analysis_agent"))
            sub.add_argument("--model", required=True)
    review = commands.add_parser("literature-review", help="Search Crossref and analyze sources.")
    review.add_argument("--project-id", required=True)
    review.add_argument("--question", required=True)
    review.add_argument("--data-classification", required=True, choices=sorted(GovernanceGate.ALLOWED_CLASSIFICATIONS))
    review.add_argument("--model", required=True)
    review.add_argument("--limit", type=int, default=10)
    review.add_argument("--external-ai-authorized", action="store_true")
    review.add_argument("--privacy-basis-confirmed", action="store_true")
    result = commands.add_parser("literature-review-result", help="Retrieve a project's literature review task.")
    result.add_argument("--project-id", required=True)
    result.add_argument("--task-id", required=True)
    return parser


def _selected_project(project_dir=None, project_id=None):
    try:
        return data_integrity.resolve_project_dir(project_dir, project_id=project_id)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return None


def _initialize_state_store(project_dir):
    store = StateStore(project_dir)
    try:
        return store.load()
    except FileNotFoundError:
        try:
            return store.initialize(research_id=project_dir.name)
        except FileExistsError:
            return store.load()


def start_research_runtime(project_dir, task_file, agent_id, model):
    task_path = Path(task_file).expanduser().resolve()
    with task_path.open("r", encoding="utf-8") as stream:
        task = json.load(stream)
    if not isinstance(task, dict):
        raise ValueError("Task JSON must contain an object.")
    _initialize_state_store(project_dir)
    ai_client = AIClient(ProviderManager(GeminiProvider()), usage_tracker=UsageTracker())
    orchestrator = CentralOrchestrator()
    orchestrator.register_agent(LiteratureReviewAgent(ai_client, model))
    orchestrator.register_agent(DataAnalysisAgent(ai_client, model))
    orchestrator.register_agent(ResearchCriticAgent(ai_client, model))
    runtime = ResearchRuntime(
        TaskManager(project_dir), ExecutionEngine(orchestrator), VerificationEngine(orchestrator)
    )
    result = runtime.run_task(agent_id, task)
    logger = setup_logger()
    logger.info("Research Lab started")
    logger.info(f"Project directory: {project_dir}")
    logger.info(f"Research task ID: {result['task_id']}")
    logger.info(f"Research task status: {result['status']}")
    logger.info(f"Environment: {settings.app_env}")
    logger.info("Data Integrity preflight: PASS")
    print(f"Research task {result['task_id']} finished with status {result['status']}; human review is required.")
    return 0


def run_project(project_dir=None, *, project_id=None, task_file=None, agent_id=None, model=None, workflow_runner=None):
    selected = _selected_project(project_dir, project_id)
    if selected is None:
        return 1
    if not data_integrity.verify(project_dir=selected):
        print("ERROR: Runtime startup stopped because integrity verification failed.")
        print("If this project has no baseline, create one explicitly with 'initialize' after reviewing its raw data.")
        return 1
    runner = workflow_runner or (lambda selected_project: start_research_runtime(selected_project, task_file, agent_id, model))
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


def main(argv=None, *, workflow_runner=None, crossref_client=None):
    arguments = build_parser().parse_args(argv)
    try:
        if arguments.command == "literature-review":
            return run_literature_review(
                project_id=arguments.project_id, question=arguments.question,
                data_classification=arguments.data_classification, model=arguments.model,
                limit=arguments.limit, external_ai_authorized=arguments.external_ai_authorized,
                privacy_basis_confirmed=arguments.privacy_basis_confirmed,
                crossref_client=crossref_client,
            )
        if arguments.command == "literature-review-result":
            return show_literature_result(arguments.project_id, arguments.task_id)
        selected = _selected_project(arguments.project_dir, arguments.project_id)
        if selected is None:
            return 1
        if arguments.command == "initialize":
            return 0 if data_integrity.initialize(project_dir=selected) else 1
        if arguments.command == "verify":
            return 0 if data_integrity.verify(project_dir=selected) else 1
        return run_project(
            selected, task_file=arguments.task_file, agent_id=arguments.agent_id,
            model=arguments.model, workflow_runner=workflow_runner,
        )
    except (CrossrefSearchError, PermissionError, FileNotFoundError, NotADirectoryError,
            OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
