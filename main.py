"""Command-line entry point for the first project-scoped research workflow."""

import argparse
import json
import re
import sys

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from agents import CentralOrchestrator, LiteratureReviewAgent, ResearchCriticAgent
from config.settings import settings
from execution_engine import ExecutionEngine
from governance import GovernanceGate
from literature_search import CrossrefClient, CrossrefSearchError
from providers import AIClient, GeminiProvider, ProviderManager
from research_runtime import ResearchRuntime
from state_store import StateStore
from task_manager import TaskManager
from verification_engine import VerificationEngine


BASE_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = BASE_DIR / "projects"


def resolve_project(project_id):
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
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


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
    *,
    project_id,
    question,
    data_classification,
    model,
    limit=10,
    external_ai_authorized=False,
    privacy_basis_confirmed=False,
    crossref_client=None,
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
        project_dir,
        Path("03_data") / "metadata" / "literature_reviews" / run_id,
    )
    search_record_path = run_dir / "search.json"
    search_record = {
        **search,
        "run_id": run_id,
        "audit_trail": [
            {
                "timestamp": search["searched_at"],
                "event": "crossref_search_completed",
                "provider": search["provider"],
                "record_count": len(search["records"]),
            }
        ],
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
        TaskManager(project_dir, store=store),
        ExecutionEngine(orchestrator),
        VerificationEngine(orchestrator),
    )

    literature_search = {
        "run_id": run_id,
        "provider": search["provider"],
        "search_query": search["search_query"],
        "searched_at": search["searched_at"],
        "requested_rows": search["requested_rows"],
        "total_results_reported": search["total_results_reported"],
        "search_record_path": search_record_path.relative_to(project_dir).as_posix(),
    }
    task = {
        "title": f"Literature review: {question.strip()}",
        "research_question": question.strip(),
        "instructions": (
            "Create an evidence map and structured interdisciplinary literature "
            "analysis covering themes, relevant theoretical frameworks, methods, "
            "findings, limitations, and research gaps. Do not assume the question "
            "belongs to Economics or prefer quantitative/econometric methods by "
            "default. Judge contribution and method fit against the research "
            "question and available evidence. Keep claims proportional to the "
            "source material and distinguish abstract evidence from metadata."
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
        "task_id": task_result["task_id"],
        "status": task_result["status"],
        "search_record_path": literature_search["search_record_path"],
        "outputs": task_result["outputs"],
        "audit_trail": [
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "literature_review_result_saved",
                "task_id": task_result["task_id"],
                "search_run_id": run_id,
                "human_review_required": True,
            }
        ],
    })

    print(f"Research task: {task_result['task_id']}")
    print(f"Task status: {task_result['status']}")
    print(f"Sources found: {len(search['records'])}")
    print(f"Search record: {search_record_path}")
    print(f"Analysis result: {result_file}")
    print("Research Critic review is included; human review is still required.")
    return 0 if task_result["status"] == "requires_review" else 1


def show_literature_result(project_id, task_id):
    project_dir = resolve_project(project_id)
    state = StateStore(project_dir).load()
    task = state["tasks"].get(task_id)
    if task is None:
        raise KeyError(f"Research task not found: {task_id}")
    print(json.dumps(task, ensure_ascii=False, indent=2))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Autonomous AI Research Lab")
    commands = parser.add_subparsers(dest="command", required=True)

    review = commands.add_parser(
        "literature-review",
        help="Search Crossref and run a project-scoped AI literature review.",
    )
    review.add_argument("--project-id", required=True)
    review.add_argument("--question", required=True)
    review.add_argument(
        "--data-classification",
        required=True,
        choices=sorted(GovernanceGate.ALLOWED_CLASSIFICATIONS),
    )
    review.add_argument("--model", required=True, help="Gemini model identifier.")
    review.add_argument("--limit", type=int, default=10)
    review.add_argument(
        "--external-ai-authorized",
        action="store_true",
        help="Explicitly attest that external AI use is authorized.",
    )
    review.add_argument(
        "--privacy-basis-confirmed",
        action="store_true",
        help="Explicitly attest that the applicable privacy basis is confirmed.",
    )

    result = commands.add_parser(
        "literature-review-result",
        help="Retrieve a completed or blocked literature review from its project.",
    )
    result.add_argument("--project-id", required=True)
    result.add_argument("--task-id", required=True)
    return parser


def main(argv=None, *, crossref_client=None):
    arguments = build_parser().parse_args(argv)
    try:
        if arguments.command == "literature-review":
            return run_literature_review(
                project_id=arguments.project_id,
                question=arguments.question,
                data_classification=arguments.data_classification,
                model=arguments.model,
                limit=arguments.limit,
                external_ai_authorized=arguments.external_ai_authorized,
                privacy_basis_confirmed=arguments.privacy_basis_confirmed,
                crossref_client=crossref_client,
            )
        return show_literature_result(arguments.project_id, arguments.task_id)
    except (CrossrefSearchError, PermissionError, FileNotFoundError,
            NotADirectoryError, OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
