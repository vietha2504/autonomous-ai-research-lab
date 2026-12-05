import json
import threading

from datetime import datetime, timezone
from pathlib import Path


class UsageTracker:
    """Track AI usage without storing prompts or sensitive content."""

    def __init__(self, log_dir="logs"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.usage_file = self.log_dir / "ai_usage.jsonl"
        self._lock = threading.Lock()

    @staticmethod
    def _validate_tokens(value, name):
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer or None.")

    def record(
        self,
        provider,
        model,
        input_tokens=None,
        output_tokens=None,
        input_cost_per_million=None,
        output_cost_per_million=None
    ):
        """Record one AI request and optionally estimate its cost."""

        if not provider or not model:
            raise ValueError("Provider and model are required.")

        self._validate_tokens(input_tokens, "input_tokens")
        self._validate_tokens(output_tokens, "output_tokens")

        for name, value in (
            ("input_cost_per_million", input_cost_per_million),
            ("output_cost_per_million", output_cost_per_million)
        ):
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or value < 0
            ):
                raise ValueError(f"{name} must be non-negative or None.")

        estimated_cost = None

        if (
            input_tokens is not None
            and output_tokens is not None
            and input_cost_per_million is not None
            and output_cost_per_million is not None
        ):
            estimated_cost = (
                input_tokens * input_cost_per_million
                + output_tokens * output_cost_per_million
            ) / 1_000_000

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": provider,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost": estimated_cost
        }

        with self._lock:
            with self.usage_file.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")

        return entry

    def summary(self):
        """Summarize recorded requests and token usage."""

        totals = {
            "requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "estimated_cost": 0.0,
            "cost_records": 0
        }

        if not self.usage_file.exists():
            return totals

        with self._lock:
            with self.usage_file.open("r", encoding="utf-8") as file:
                for line in file:
                    if not line.strip():
                        continue

                    entry = json.loads(line)

                    totals["requests"] += 1
                    totals["input_tokens"] += entry.get("input_tokens") or 0
                    totals["output_tokens"] += entry.get("output_tokens") or 0

                    cost = entry.get("estimated_cost")

                    if cost is not None:
                        totals["estimated_cost"] += cost
                        totals["cost_records"] += 1

        return totals
